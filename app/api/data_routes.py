"""Price updates: trigger the GitHub Actions workflow, follow it, and pull its result.

The workflow (.github/workflows/update-prices.yml) fetches new sessions, validates them and
commits data/updates/vnindex_updates.csv. The web app then downloads that file (sync) so the
new sessions are used immediately, before the redeploy finishes.
"""
import json
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from app import config
from app.api.routes import ApiError
from app.api.state import state
from app.services import market_updates as mu

router = APIRouter(prefix="/api/data")
GITHUB_API = "https://api.github.com"
_cooldown = {"last": 0.0}
_cooldown_lock = threading.Lock()
COOLDOWN_SECONDS = 60


def _github(method, path, token=None, body=None, accept="application/vnd.github+json", timeout=15):
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vnrisk-app"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(GITHUB_API + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ApiError("Không kết nối được GitHub. Kiểm tra internet rồi thử lại.", 503)


def _status_payload():
    base = state.base_history
    history = state.history
    updates = mu.read_updates() if mu.UPDATES_CSV.exists() else None
    return {
        "base_end": f"{base.index[-1]:%Y-%m-%d}",
        "history_end": f"{history.index[-1]:%Y-%m-%d}",
        "update_sessions": int(len(history) - len(base)),
        "updates_file": updates is not None,
        "updates_error": state.updates_error,
        "source": mu.SOURCE_NAME,
        "repo": config.GITHUB_REPO,
        "workflow": config.UPDATE_WORKFLOW,
        "dispatch_available": bool(config.GITHUB_DISPATCH_TOKEN and config.GITHUB_REPO),
        "actions_url": f"https://github.com/{config.GITHUB_REPO}/actions/workflows/{config.UPDATE_WORKFLOW}",
    }


@router.get("/status")
async def data_status():
    return await run_in_threadpool(_status_payload)


@router.post("/refresh")
async def data_refresh():
    """Start the update workflow on GitHub Actions."""
    if not config.GITHUB_DISPATCH_TOKEN:
        raise ApiError("Chưa cấu hình GITHUB_DISPATCH_TOKEN trên máy chủ nên không kích hoạt được GitHub Actions. "
                       "Vẫn có thể dùng “Đồng bộ” để lấy dữ liệu workflow định kỳ đã cập nhật.")
    with _cooldown_lock:
        wait = COOLDOWN_SECONDS - (time.time() - _cooldown["last"])
        if wait > 0:
            raise ApiError(f"Vừa kích hoạt cập nhật. Vui lòng chờ {int(wait) + 1} giây.", 429)
        _cooldown["last"] = time.time()
    started = datetime.now(timezone.utc).replace(microsecond=0)
    path = f"/repos/{config.GITHUB_REPO}/actions/workflows/{config.UPDATE_WORKFLOW}/dispatches"
    status, raw = await run_in_threadpool(_github, "POST", path, config.GITHUB_DISPATCH_TOKEN, {"ref": config.GITHUB_BRANCH})
    if status != 204:
        with _cooldown_lock:
            _cooldown["last"] = 0.0
        hint = {401: "token không hợp lệ hoặc đã hết hạn", 403: "token thiếu quyền Actions: write",
                404: "không tìm thấy repo/workflow hoặc token không có quyền"}.get(status, f"HTTP {status}")
        raise ApiError(f"GitHub từ chối kích hoạt workflow ({hint}).", 502)
    return {"dispatched": True, "since": started.isoformat().replace("+00:00", "Z"),
            "actions_url": f"https://github.com/{config.GITHUB_REPO}/actions/workflows/{config.UPDATE_WORKFLOW}"}


@router.get("/refresh/status")
async def data_refresh_status(since: str = ""):
    """Latest manual run of the update workflow created at/after `since` (ISO UTC)."""
    path = f"/repos/{config.GITHUB_REPO}/actions/workflows/{config.UPDATE_WORKFLOW}/runs?event=workflow_dispatch&per_page=5"
    status, raw = await run_in_threadpool(_github, "GET", path, config.GITHUB_DISPATCH_TOKEN or None)
    if status != 200:
        raise ApiError(f"Không đọc được trạng thái workflow (HTTP {status}).", 502)
    runs = json.loads(raw.decode("utf-8")).get("workflow_runs", [])
    if since:
        try:
            floor = datetime.fromisoformat(since.replace("Z", "+00:00")) - timedelta(seconds=30)
        except ValueError:
            raise ApiError("Tham số since không hợp lệ.")
        runs = [r for r in runs if datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= floor]
    if not runs:
        return {"found": False, "status": "queued", "conclusion": None, "url": None}
    run = runs[0]
    return {"found": True, "status": run["status"], "conclusion": run["conclusion"], "url": run["html_url"],
            "created_at": run["created_at"], "updated_at": run["updated_at"]}


def _sync():
    path = f"/repos/{config.GITHUB_REPO}/contents/data/updates/{mu.UPDATES_CSV.name}?ref={config.GITHUB_BRANCH}"
    status, raw = _github("GET", path, config.GITHUB_DISPATCH_TOKEN or None, accept="application/vnd.github.raw")
    if status == 404:
        return {"synced": False, "message": "Repo chưa có dữ liệu cập nhật nào.", **_status_payload()}
    if status != 200:
        raise ApiError(f"Không tải được dữ liệu cập nhật từ GitHub (HTTP {status}).", 502)
    if len(raw) > config.MAX_UPLOAD_BYTES:
        raise ApiError("File cập nhật trên GitHub quá lớn.")
    before = f"{state.history.index[-1]:%Y-%m-%d}"
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / mu.UPDATES_CSV.name
        candidate.write_bytes(raw)
        mu.merge_history(state.base_history, mu.read_updates(candidate))  # validate before replacing
        mu.UPDATES_CSV.parent.mkdir(parents=True, exist_ok=True)
        tmp_target = mu.UPDATES_CSV.with_suffix(".tmp")
        tmp_target.write_bytes(raw)
        tmp_target.replace(mu.UPDATES_CSV)
    state.reload_updates()
    payload = _status_payload()
    changed = payload["history_end"] != before
    message = (f"Đã cập nhật dữ liệu đến {datetime.strptime(payload['history_end'], '%Y-%m-%d'):%d/%m/%Y}."
               if changed else "Dữ liệu đã là mới nhất.")
    return {"synced": True, "changed": changed, "message": message, **payload}


@router.post("/sync")
async def data_sync():
    """Download data/updates/vnindex_updates.csv from the repository, validate it and use it."""
    return await run_in_threadpool(_sync)
