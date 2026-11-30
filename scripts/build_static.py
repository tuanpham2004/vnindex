"""Build the static GitHub Pages site into site/.

Every number is taken from the running FastAPI app (through TestClient), so the static
site shows exactly what the server version shows. Nothing is recomputed differently.

Usage: python scripts/build_static.py [--out site] [--base /vnindex] [--worker-url URL]
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KERAS_BACKEND", "torch")

import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]
HYBRIDS = ["GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def cpu_model():
    """CPU model name: machines with the same instruction set can still round float32 differently."""
    import platform

    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def engine_fingerprint():
    """Hash of everything that determines a forecast besides the input data."""
    h = hashlib.sha256()
    for path in sorted((ROOT / "models").iterdir()) + [ROOT / "app/services/prediction.py", ROOT / "requirements.txt"]:
        if path.is_file():
            h.update(path.name.encode())
            h.update(path.read_bytes())
    # float32 network inference can differ in the last bits between CPU instruction sets, so
    # results are only reused on the same kind of machine (keeps the parity gate exact).
    import platform

    import torch

    cap = torch.backends.cpu.get_cpu_capability() if hasattr(torch.backends.cpu, "get_cpu_capability") else ""
    h.update(f"{platform.system()}|{platform.machine()}|{torch.__version__}|{cap}|{torch.get_num_threads()}|{cpu_model()}".encode())
    return h.hexdigest()[:20]


def load_previous(source):
    """Previous forecast.json from a URL or a local path; {} if unavailable."""
    if not source:
        return {}
    try:
        if source.startswith("http"):
            req = urllib.request.Request(source, headers={"User-Agent": "vnrisk-build"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        return json.loads(Path(source).read_text(encoding="utf-8"))
    except Exception as exc:  # first build, or the site is not published yet
        print(f"  no reusable forecasts ({type(exc).__name__})")
        return {}


def get(client, url):
    r = client.get(url)
    if r.status_code != 200:
        raise RuntimeError(f"{url}: HTTP {r.status_code} {r.text[:200]}")
    return r.json()


def build_data(client, out, worker_url, reuse_from=""):
    from app import config
    from app.api.state import state
    from app.services import market_updates as mu
    from app.services.assistant import NOTES, ResearchTools

    data = out / "data"
    meta = get(client, "/api/meta")
    meta["built_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    # Same expression as calculate_var / ResearchTools: inv_cdf(1 - confidence).
    meta["z"] = {str(c): NormalDist().inv_cdf(1 - c / 100) for c in (95, 99)}
    meta["update"] = {
        "base_end": f"{state.base_history.index[-1]:%Y-%m-%d}",
        "history_end": f"{state.history.index[-1]:%Y-%m-%d}",
        "update_sessions": int(len(state.history) - len(state.base_history)),
        "updates_error": state.updates_error,
        "source": mu.SOURCE_NAME,
        "repo": config.GITHUB_REPO,
        "workflow": config.UPDATE_WORKFLOW,
        "dispatch_available": bool(worker_url),
        "worker_url": worker_url or None,
        "actions_url": f"https://github.com/{config.GITHUB_REPO}/actions/workflows/{config.UPDATE_WORKFLOW}",
    }
    dump(data / "meta.json", meta)
    dump(data / "overview.json", get(client, "/api/overview"))
    dump(data / "market.json", get(client, "/api/market?range=all"))
    dump(data / "historical.json", get(client, "/api/historical"))
    evaluation = get(client, "/api/evaluation")
    dump(data / "evaluation.json", evaluation)

    # Risk: capital = 1, the browser scales the VND columns (both are linear in capital).
    # One file per period: {model}_{conf}.json = all sessions, _test = thesis Test set, _live = sessions after Test.
    for model in MODELS:
        for conf in (95, 99):
            whole = get(client, f"/api/risk?model={model}&confidence={conf}&capital=1")
            dump(data / "risk" / f"{model}_{conf}.json", whole)
            dump(data / "risk" / f"{model}_{conf}_test.json", get(client, f"/api/risk?model={model}&confidence={conf}&capital=1&period=test"))
            if whole["live_sessions"]:
                dump(data / "risk" / f"{model}_{conf}_live.json", get(client, f"/api/risk?model={model}&confidence={conf}&capital=1&period=live"))
    for hybrid in HYBRIDS:
        dump(data / "hybrid" / f"{hybrid}.json", get(client, f"/api/risk/hybrid?hybrid={hybrid}"))

    # Methodology demo: the curated Test sessions.
    index = get(client, "/api/journey/dates")
    dump(data / "journey" / "index.json", index)
    for item in index["dates"]:
        dump(data / "journey" / f"{item['date']}.json", get(client, f"/api/journey?date={item['date']}"))

    # T+1 forecast for every possible cutoff (each session from the end of Validation to the latest).
    # An entry is reused from the previous build only if the data up to that cutoff and the
    # model/inference files are byte-identical (fingerprint), so results never go stale.
    history = state.history
    start = time.time()
    cutoffs = [d for d in history.index if d >= pd.Timestamp(meta["splits"]["validation_end"])]
    engine_fp = engine_fingerprint()
    previous = load_previous(reuse_from)
    old_items = previous.get("items", {}) if previous.get("engine") == engine_fp else {}
    forecasts, reused = {}, 0
    for i, day in enumerate(cutoffs, 1):
        key = f"{day:%Y-%m-%d}"
        fp = hashlib.sha256(pd.util.hash_pandas_object(history.loc[:day], index=True).values.tobytes()).hexdigest()[:20]
        if key in old_items and old_items[key].get("fp") == fp:
            forecasts[key] = old_items[key]
            reused += 1
            continue
        r = client.post("/api/forecast", data={"cutoff": key})
        if r.status_code != 200:
            raise RuntimeError(f"forecast {day:%Y-%m-%d}: {r.text[:200]}")
        body = r.json()
        forecasts[body["cutoff"]] = {
            "fp": fp, "mu": body["mu"], "sessions_used": body["sessions_used"],
            "rows": [[row["Model"], row["Sigma"], row["Baseline"], row["Residual"], row["Lambda"]] for row in body["rows"]],
        }
        if i % 100 == 0:
            print(f"  forecasts {i}/{len(cutoffs)} ({time.time() - start:.0f}s)")
    dump(data / "forecast.json", {"engine": engine_fp, "columns": ["Model", "Sigma", "Baseline", "Residual", "Lambda"],
                                   "dates": list(forecasts), "items": forecasts})
    print(f"  {len(forecasts)} cutoffs ({reused} reused) in {time.time() - start:.0f}s")

    # Offline assistant: deterministic tool outputs; routing/formatting is done in the browser.
    tools = ResearchTools(config.ROOT, forecast_loader=lambda: (_ for _ in ()).throw(RuntimeError("not used")))
    assistant = {
        "notes": [list(n) for n in NOTES],
        "scores": {f"{split}|{metric}": tools.run("scores", split=split, metric=metric)
                   for split in ("Test", "Validation") for metric in ("MSE", "MAE")},
        "backtest": {str(c): tools.run("backtest", confidence=c) for c in (95, 99)},
        "dm": tools.run("dm"),
        "config": tools.run("config"),
    }
    dump(data / "assistant.json", json.loads(json.dumps(assistant, allow_nan=True).replace("NaN", "null")))
    return meta


def render_pages(out, base, worker_url):
    from app.web import pages

    env = pages.templates.env
    env.globals.update(base=base, static_site=True, worker_url=worker_url or None)
    site = pages._site()
    for p in pages.PAGES:
        extra = pages.methodology_context() if p["key"] == "methodology" else {}
        html = env.get_template(f"{p['key']}.html").render(page=p, pages=pages.PAGES, site=site, **extra)
        target = out / (p["path"].strip("/") or ".") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
    error_page = {"key": "error", "path": "/404", "title": "Không tìm thấy trang", "icon": "info", "group": "", "purpose": ""}
    (out / "404.html").write_text(env.get_template("error.html").render(page=error_page, pages=pages.PAGES, site=site, status_code=404),
                                  encoding="utf-8")
    env.globals.update(base="", static_site=False, worker_url=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "site"))
    parser.add_argument("--base", default="", help='URL prefix, e.g. "/vnindex" for a GitHub project page')
    parser.add_argument("--worker-url", default=os.getenv("WORKER_URL", ""))
    parser.add_argument("--reuse-from", default="", help="previous data/forecast.json (URL or path) to reuse unchanged cutoffs")
    args = parser.parse_args()
    out = Path(args.out)
    base = args.base.rstrip("/")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    from app.main import app

    with TestClient(app) as client:
        from app.api.state import state

        state.wait()
        meta = build_data(client, out, args.worker_url.rstrip("/"), args.reuse_from)
        render_pages(out, base, args.worker_url.rstrip("/"))
    shutil.copytree(ROOT / "app" / "static", out / "static")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"Site built in {out} ({size:.1f} MB); data to {meta['history_end']}; base '{base or '/'}'.")


if __name__ == "__main__":
    main()
