"""HTML routes. Pages are rendered server-side; data is loaded by small per-page scripts from /api."""
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from app.config import ROOT

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=ROOT / "app" / "templates")
# Globals let the same templates render the server app (base "") and the static GitHub Pages site.
templates.env.globals.update(base="", static_site=False, worker_url=None)


def _asset_version():
    """Short content hash of app/static: appended to CSS/JS URLs so a new deploy is never served from cache."""
    import hashlib

    h = hashlib.sha256()
    for path in sorted((ROOT / "app" / "static").rglob("*")):
        if path.is_file():
            h.update(path.relative_to(ROOT).as_posix().encode())
            h.update(path.read_bytes())
    return h.hexdigest()[:10]


templates.env.globals["asset_version"] = _asset_version()

PAGES = [
    {"key": "overview", "path": "/", "title": "Tổng quan", "icon": "layout-dashboard", "group": "Tổng quan",
     "purpose": "Hệ thống dự báo biến động & quản trị rủi ro VN-Index"},
    {"key": "market", "path": "/market", "title": "Thị trường", "icon": "chart-line", "group": "Tổng quan",
     "purpose": "Diễn biến VN-Index, khối lượng, lợi suất log và volatility proxy."},
    {"key": "methodology", "path": "/methodology", "title": "Phương pháp", "icon": "book-open", "group": "Tổng quan",
     "purpose": "Quy trình dữ liệu, biến mục tiêu, 8 mô hình và cách tính VaR."},
    {"key": "forecast", "path": "/forecast", "title": "Dự báo T+1", "icon": "crosshair", "group": "Dự báo & rủi ro",
     "purpose": "Chạy 8 mô hình đã lưu cho phiên giao dịch liền sau ngày dữ liệu cuối."},
    {"key": "historical", "path": "/historical", "title": "Dự báo lịch sử", "icon": "history", "group": "Dự báo & rủi ro",
     "purpose": "So sánh sigma dự báo với Sigma_Target trên tập Test."},
    {"key": "risk", "path": "/risk", "title": "Quản trị rủi ro", "icon": "shield-check", "group": "Dự báo & rủi ro",
     "purpose": "VaR một phiên, vi phạm và kiểm định backtest ngoài mẫu."},
    {"key": "evaluation", "path": "/evaluation", "title": "Đánh giá mô hình", "icon": "chart-column", "group": "Dự báo & rủi ro",
     "purpose": "Sai số dự báo, backtest VaR và kiểm định Diebold–Mariano."},
    {"key": "assistant", "path": "/assistant", "title": "Trợ lý AI", "icon": "message-square", "group": "Trợ lý", "badge": "Beta",
     "purpose": "Hỏi đáp tiếng Việt dựa trên dữ liệu và mô hình đã lưu."},
]
BY_KEY = {p["key"]: p for p in PAGES}


def _site():
    from app.api.routes import market_frame, model_config

    cfg = model_config()
    market = market_frame()
    return {
        "data_start": f"{market.Date.iloc[0]:%d/%m/%Y}",
        "data_end": f"{market.Date.iloc[-1]:%d/%m/%Y}",
        "train_end": cfg["train_end"],
        "validation_end": cfg["validation_end"],
        "test_end": cfg["test_end"],
    }


def render(request: Request, key: str, status_code: int = 200, **extra):
    page = BY_KEY[key]
    context = {"page": page, "pages": PAGES, "site": _site(), **extra}
    return templates.TemplateResponse(request, f"{key}.html", context, status_code=status_code)


def render_error(request: Request, status_code: int):
    page = {"key": "error", "path": request.url.path, "title": "Không tìm thấy trang" if status_code == 404 else "Lỗi",
            "icon": "info", "group": "", "purpose": ""}
    context = {"page": page, "pages": PAGES, "site": _site(), "status_code": status_code}
    return templates.TemplateResponse(request, "error.html", context, status_code=status_code)


def _page(key):
    async def handler(request: Request):
        return render(request, key)
    handler.__name__ = f"page_{key}"
    return handler


for _p in PAGES:
    if _p["key"] != "methodology":
        router.add_api_route(_p["path"], _page(_p["key"]), methods=["GET"])


def methodology_context():
    """Extra template context for the Methodology page (shared with the static build)."""
    import pandas as pd

    from app.api.routes import model_config
    from app.services import data
    from app.services.assistant import NOTES

    cfg = model_config()
    market = data.market()
    start, end = market.Date.iloc[0], market.Date.iloc[-1]
    train_end, val_end = pd.Timestamp(cfg["train_end"]), pd.Timestamp(cfg["validation_end"])
    sessions = [int((market.Date <= train_end).sum()), int(((market.Date > train_end) & (market.Date <= val_end)).sum()),
                int((market.Date > val_end).sum())]
    total = sum(sessions)
    timeline = [
        {"name": "Train", "color": "#1D1C1A", "sessions": sessions[0], "width": 100 * sessions[0] / total,
         "range": f"{start:%d/%m/%Y} – {train_end:%d/%m/%Y}"},
        {"name": "Validation", "color": "#5F5C56", "sessions": sessions[1], "width": 100 * sessions[1] / total,
         "range": f"{train_end + pd.Timedelta(days=1):%d/%m/%Y} – {val_end:%d/%m/%Y}"},
        {"name": "Test", "color": "#8A867E", "sessions": sessions[2], "width": 100 * sessions[2] / total,
         "range": f"{val_end + pd.Timedelta(days=1):%d/%m/%Y} – {end:%d/%m/%Y}"},
    ]
    notes = {key: text for key, _, text in NOTES}
    return {"cfg": cfg, "notes": notes, "timeline": timeline,
            "lambdas": data.lambdas()[["Hybrid", "Lambda"]].to_dict("records")}


@router.get("/methodology")
async def methodology(request: Request):
    return render(request, "methodology", **methodology_context())
