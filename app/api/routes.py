"""JSON endpoints under /api. Business logic lives in app.services; this layer only adapts I/O."""
import hashlib
import io
import json
import math
import platform
import threading
from statistics import NormalDist
from functools import lru_cache
from importlib import metadata

import numpy as np
import pandas as pd
from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from app import config
from app.api.schemas import (AssistantRequest, AssistantResponse, ForecastVarRequest, ForecastVarResponse,
                             HealthResponse, HybridName, ModelName)
from app.api.state import state
from app.services import data
from app.services.risk import MODELS, P_COLS, compare_models, historical_var, load_predictions, test_decision

router = APIRouter(prefix="/api")

FAMILIES = {
    "GARCH": "econometric", "APARCH": "econometric", "FIAPARCH": "econometric",
    "LSTM": "deep", "GRU": "deep",
    "GRU-GARCH": "hybrid", "GRU-APARCH": "hybrid", "GRU-FIAPARCH": "hybrid",
}
TESTS = [
    ("Binomial", "Binomial_p", "Tỷ lệ vi phạm bằng alpha"),
    ("Kupiec", "Kupiec_p", "Tỷ lệ vi phạm bằng alpha"),
    ("Christoffersen Independence", "Independence_p", "Các vi phạm độc lập theo thời gian"),
    ("Conditional Coverage", "Conditional_Coverage_p", "Đúng tỷ lệ và độc lập"),
]
OFFLINE_FALLBACK = ("Chế độ nội bộ chưa hiểu hoặc không hỗ trợ câu hỏi này. Hãy chọn câu gợi ý, nhập vốn và mô hình "
                    "ở phần thiết lập, hoặc dùng chế độ AI. Hệ thống không dự báo chiều giá hay mặc định dự báo thị trường hôm nay.")


class ApiError(Exception):
    """Error with a Vietnamese message and HTTP status, rendered as {"error": message}."""

    def __init__(self, message, status=422):
        super().__init__(message)
        self.message = message
        self.status = status


# ---------- helpers ----------

def records(df):
    """DataFrame -> list of dicts; dates as YYYY-MM-DD, NaN/inf as null."""
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = df[col].dt.strftime("%Y-%m-%d")
    df = df.replace([np.inf, -np.inf], np.nan)
    return json.loads(df.to_json(orient="records", double_precision=15))


def clean(obj):
    """Recursively replace non-finite floats with None so JSON encoding never fails."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return obj


@lru_cache(maxsize=1)
def model_config():
    return json.loads((config.MODEL_DIR / "model_config.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def test_frame():
    return load_predictions(config.PREDICTIONS_CSV)


@lru_cache(maxsize=1)
def market_frame():
    return data.market()


_extended_cache = {}


def extended_market():
    """Research market data plus sessions appended from data/updates (r, sigma_target via make_features)."""
    base = market_frame()
    history = state.history  # waits for the data only, never for the models
    key = (len(history), f"{history.index[-1]:%Y-%m-%d}")
    if key not in _extended_cache:
        if len(history) == len(state.base_history):
            frame = base
        else:
            from app.services.prediction import make_features

            f = make_features(history, model_config()["fiszeder_scale"])
            extra = f.loc[f.index > base.Date.iloc[-1], ["VN_Index", "Open", "High", "Low", "Volume", "r", "sigma_target"]]
            extra = extra.rename_axis("Date").reset_index()
            frame = pd.concat([base, extra], ignore_index=True)
        _extended_cache.clear()
        _extended_cache[key] = frame
    return _extended_cache[key]


PERIODS = {"all": "Toàn bộ", "test": "Tập Test", "live": "Sau Test"}
_predictions_cache = {}
_predictions_lock = threading.Lock()


def predictions_frame():
    """Out-of-sample forecasts up to the latest session.

    Test rows are `results/test_predictions.csv` unchanged. Every session after the Test end that is in
    data/updates gets the same columns, built exactly like the thesis notebook: sigma from the saved models
    (`PredictionEngine.replay`, information up to the previous session), Actual_Return = r, Sigma_Target =
    Fiszeder-scaled Garman–Klass sigma, rolling_mean = mean of the previous 60 returns (as stored for Test).
    Column `Period` is "test" or "live".
    """
    test = test_frame()
    history = state.history
    digest = hashlib.sha256(pd.util.hash_pandas_object(history, index=True).values.tobytes()).hexdigest()
    with _predictions_lock:
        if digest in _predictions_cache:
            return _predictions_cache[digest]
        cols = ["Date", "Actual_Return", "Sigma_Target", "rolling_mean", *MODELS]
        frame = test[cols].assign(Period="test")
        new = history.index[history.index > test.Date.max()]
        if len(new):
            from app.services.prediction import make_features

            f = make_features(history, model_config()["fiszeder_scale"])
            sigma = state.replay(history, new)
            extra = pd.DataFrame({
                "Date": new,
                "Actual_Return": f["r"].loc[new].to_numpy(dtype=float),
                "Sigma_Target": f["sigma_target"].loc[new].to_numpy(dtype=float),
                # Mean of the 60 returns before the session: matches the stored Test column to ~1e-18
                # and equals the `mu` of the T+1 forecast made at the previous session.
                "rolling_mean": f["r"].shift(1).rolling(60).mean().loc[new].to_numpy(dtype=float),
            })
            for m in MODELS:
                extra[m] = sigma[m].to_numpy(dtype=float)
            frame = pd.concat([frame, extra.assign(Period="live")], ignore_index=True)
        _predictions_cache.clear()
        _predictions_cache[digest] = frame
        return frame


def period_frame(period):
    """Rows of `predictions_frame()` for one period key (all | test | live)."""
    df = predictions_frame()
    if period != "all":
        df = df.loc[df.Period.eq(period)].reset_index(drop=True)
    if df.empty:
        raise ApiError("Chưa có phiên nào sau tập Test. Bấm “Cập nhật giá mới nhất” để tải dữ liệu mới.")
    return df


def period_info():
    """Boundaries shared by the Historical and Risk pages."""
    full = predictions_frame()
    test = full.loc[full.Period.eq("test")]
    live = full.loc[full.Period.eq("live")]
    return {
        "test_start": f"{test.Date.min():%Y-%m-%d}", "test_end": f"{test.Date.max():%Y-%m-%d}",
        "data_start": f"{full.Date.min():%Y-%m-%d}", "data_end": f"{full.Date.max():%Y-%m-%d}",
        "live_start": f"{live.Date.min():%Y-%m-%d}" if len(live) else None,
        "test_sessions": int(len(test)), "live_sessions": int(len(live)),
    }


def min_sigma():
    return float(model_config()["min_sigma"])


def parse_day(value, label="Ngày"):
    try:
        day = pd.Timestamp(value)
    except (ValueError, TypeError):
        raise ApiError(f"{label} không hợp lệ: {value}")
    if pd.isna(day):
        raise ApiError(f"{label} không hợp lệ: {value}")
    return day.normalize()


def apply_cutoff(history, cutoff):
    """Keep sessions known up to `cutoff` (inclusive). Cutoff cannot precede the end of Validation."""
    if not cutoff:
        return history
    day = parse_day(cutoff, "Ngày cutoff")
    earliest = pd.Timestamp(model_config()["validation_end"])
    if day < earliest:
        raise ApiError(f"Ngày cutoff phải từ {earliest:%d/%m/%Y} (hết Validation) trở về sau.")
    trimmed = history.loc[:day]
    if trimmed.empty:
        raise ApiError("Không có dữ liệu trước ngày cutoff.")
    return trimmed


class NamedBytes(io.BytesIO):
    """BytesIO with a `.name`, the interface `read_upload` expects."""

    def __init__(self, payload, name):
        super().__init__(payload)
        self.name = name


# ---------- endpoints ----------

@router.get("/health", response_model=HealthResponse)
def health():
    versions = {"python": platform.python_version()}
    for pkg in ("fastapi", "keras", "torch", "scikit-learn", "numpy", "pandas"):
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = "n/a"
    return HealthResponse(ready=state.ready, loading=state.loading, error=state.error, versions=versions)


@router.get("/meta")
def meta():
    cfg = model_config()
    market = market_frame()
    test = test_frame()
    last = extended_market().iloc[-1]
    lambdas = data.lambdas()
    return {
        "data_start": f"{market.Date.iloc[0]:%Y-%m-%d}",
        "data_end": f"{market.Date.iloc[-1]:%Y-%m-%d}",
        "sessions": int(len(market)),
        "splits": {
            "train_end": cfg["train_end"],
            "validation_end": cfg["validation_end"],
            "test_start": f"{test.Date.min():%Y-%m-%d}",
            "test_end": cfg["test_end"],
            "test_sessions": int(len(test)),
        },
        "models": cfg["models"],
        "families": FAMILIES,
        "lookback": cfg["lookback"],
        "features": cfg["features"],
        "min_sigma": cfg["min_sigma"],
        "lambdas": records(lambdas[["Hybrid", "Lambda"]]),
        "last_close": float(last.VN_Index),
        "last_sigma_target": float(last.sigma_target),
        "history_end": f"{last.Date:%Y-%m-%d}",
        "z": {str(c): NormalDist().inv_cdf(1 - c / 100) for c in (95, 99)},  # same expression as calculate_var
        "llm_available": bool(config.OPENAI_API_KEY),
        "llm_model": config.OPENAI_MODEL,
    }


@router.get("/overview")
def overview():
    market = extended_market()
    scores = data.scores()
    bt = data.backtest()
    dm = data.dm()
    test_scores = scores.loc[scores.Set.eq("Test")].sort_values("MSE")
    best = test_scores.iloc[0]
    b99 = bt.loc[np.isclose(bt.alpha, .01)].copy()
    b99["Gap"] = (b99.Hit_Rate - b99.alpha).abs()
    close99 = b99.sort_values("Gap").iloc[0]
    hybrid_rows = dm.loc[dm.Group.eq("Hybrid > Baseline")] if "Group" in dm else dm.iloc[0:0]
    gru_rows = dm.loc[dm.Group.eq("GRU > Hybrid")] if "Group" in dm else dm.iloc[0:0]
    one_year = market.loc[market.Date > market.Date.iloc[-1] - pd.DateOffset(years=1), ["Date", "VN_Index"]]
    return {
        "best_test_mse": {"model": best.Model, "mse": float(best.MSE), "mae": float(best.MAE)},
        "var99_closest": {"model": close99.Model, "hits": int(close99.Hits), "n": int(close99.N),
                          "expected": float(close99.Expected_Hits), "hit_rate": float(close99.Hit_Rate)},
        "dm_summary": {
            "hybrid_beats_baseline": int(hybrid_rows.Significant.sum()) if len(hybrid_rows) else 0,
            "hybrid_total": int(len(hybrid_rows)),
            "gru_beats_hybrid": int(gru_rows.Significant.sum()) if len(gru_rows) else 0,
            "gru_total": int(len(gru_rows)),
        },
        "test_ranking": records(test_scores[["Model", "MSE", "MAE"]]),
        "series": records(one_year),
    }


@router.get("/market")
def market(range: str = Query("1y", pattern="^(1y|3y|all)$")):
    df = extended_market()
    if range != "all":
        years = 1 if range == "1y" else 3
        df = df.loc[df.Date > df.Date.iloc[-1] - pd.DateOffset(years=years)]
    cols = ["Date", "VN_Index", "Open", "High", "Low", "Volume", "r", "sigma_target"]
    return {"range": range, "period": data.period(df), "rows": records(df[cols])}


@router.get("/historical")
def historical(models: str = "", start: str = "", end: str = ""):
    chosen = [m for m in models.split(",") if m] if models else list(MODELS)
    unknown = [m for m in chosen if m not in MODELS]
    if unknown:
        raise ApiError(f"Mô hình không hợp lệ: {', '.join(unknown)}")
    lo = parse_day(start, "Ngày bắt đầu") if start else None
    hi = parse_day(end, "Ngày kết thúc") if end else None
    if lo is not None and hi is not None and lo > hi:
        raise ApiError("Ngày bắt đầu phải trước ngày kết thúc.")
    df = predictions_frame()
    lo = df.Date.min() if lo is None else lo
    hi = df.Date.max() if hi is None else hi
    view = df.loc[df.Date.between(lo, hi)]
    if view.empty:
        raise ApiError("Không có phiên dự báo trong khoảng ngày đã chọn.")
    errors = []
    for m in chosen:
        e = view[m] - view.Sigma_Target
        errors.append({"Model": m, "MSE": float((e**2).mean()), "MAE": float(e.abs().mean()), "N": int(len(view))})
    errors.sort(key=lambda r: r["MSE"])
    return {
        "start": f"{view.Date.min():%Y-%m-%d}", "end": f"{view.Date.max():%Y-%m-%d}",
        **period_info(),
        "models": chosen,
        "rows": records(view[["Date", "Sigma_Target", *chosen]]),
        "errors": errors,
    }


@router.get("/evaluation")
def evaluation():
    scores = data.scores()
    bt = data.backtest().copy()
    for p in P_COLS:
        bt[p + "_Decision"] = bt[p].map(test_decision)
    dm = data.dm()
    return {
        "scores": records(scores),
        "backtest": records(bt),
        "dm": records(dm),
        "dm_has_metric": "Metric" in dm.columns,
    }


@router.get("/risk")
def risk(model: ModelName = "GRU-FIAPARCH", confidence: int = Query(99, ge=95, le=99), capital: float = Query(100_000_000, ge=0, le=1e15),
         period: str = Query("all", pattern="^(all|test|live)$")):
    if confidence not in (95, 99):
        raise ApiError("Độ tin cậy chỉ nhận 95 hoặc 99.")
    df = period_frame(period)
    alpha = (100 - confidence) / 100
    series = historical_var(df, model, alpha, min_sigma(), capital)
    comparison = compare_models(df, alpha, min_sigma())
    summary = comparison.set_index("Model").loc[model]
    decisions = [{"test": name, "h0": h0, "p": clean(float(summary[col])), "decision": test_decision(summary[col])}
                 for name, col, h0 in TESTS]
    return {
        "model": model, "confidence": confidence, "alpha": alpha, "capital": capital,
        "period": [f"{df.Date.min():%Y-%m-%d}", f"{df.Date.max():%Y-%m-%d}"],
        "scope": period, "scope_label": PERIODS[period], **period_info(),
        "summary": clean({k: (float(v) if isinstance(v, (int, float, np.number)) else v) for k, v in summary.items()}),
        "kupiec_decision": test_decision(summary["Kupiec_p"]),
        "decisions": decisions,
        "comparison": records(comparison),
        "series": records(series),
    }


@router.get("/risk/hybrid")
def risk_hybrid(hybrid: HybridName = "GRU-FIAPARCH", date: str = ""):
    df = predictions_frame()
    base = hybrid[4:]
    lam = float(data.lambdas().set_index("Hybrid").loc[hybrid, "Lambda"])
    if date:
        day = parse_day(date)
        match = df.loc[df.Date.eq(day)]
        if match.empty:
            raise ApiError("Ngày đã chọn không có dự báo (chỉ từ phiên đầu tập Test đến phiên mới nhất).")
        row = match.iloc[0]
    else:
        row = df.iloc[-1]
    baseline, value = float(row[base]), float(row[hybrid])
    return {
        "hybrid": hybrid, "baseline_model": base, "date": f"{row.Date:%Y-%m-%d}",
        "baseline": baseline, "lambda": lam, "correction": value - baseline, "value": value,
        "sigma_target": float(row.Sigma_Target), "row_period": row.Period, **period_info(),
        "dates": [f"{d:%Y-%m-%d}" for d in df.Date],
        "series": records(df[["Date", "Sigma_Target", base, hybrid]]),
    }


@router.get("/risk/export")
def risk_export(model: ModelName = "GRU-FIAPARCH", confidence: int = Query(99, ge=95, le=99), capital: float = Query(100_000_000, ge=0, le=1e15),
                period: str = Query("all", pattern="^(all|test|live)$")):
    if confidence not in (95, 99):
        raise ApiError("Độ tin cậy chỉ nhận 95 hoặc 99.")
    series = historical_var(period_frame(period), model, (100 - confidence) / 100, min_sigma(), capital)
    payload = series.to_csv(index=False).encode("utf-8-sig")
    suffix = "" if period == "all" else f"_{period}"
    return Response(payload, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="var_{model}_{confidence}{suffix}.csv"'})


@router.post("/forecast")
async def forecast(file: UploadFile | None = File(None), cutoff: str | None = Form(None)):
    payload, filename = None, None
    if file is not None and file.filename:
        filename = file.filename
        if not filename.lower().endswith((".csv", ".xlsx")):
            raise ApiError("Chỉ nhận file .csv hoặc .xlsx (sheet Index).")
        payload = await file.read(config.MAX_UPLOAD_BYTES + 1)
        if len(payload) > config.MAX_UPLOAD_BYTES:
            raise ApiError("File vượt quá 5 MB.")
        if not payload:
            raise ApiError("File rỗng.")

    def work():
        from app.services.prediction import append_new, read_upload

        history = state.history
        base_end = history.index[-1]
        added = 0
        if payload is not None:
            try:
                new = read_upload(NamedBytes(payload, filename))
            except ValueError:
                raise  # Vietnamese validation message from normalize_market
            except Exception as exc:
                raise ApiError(f"Không đọc được file ({type(exc).__name__}). Kiểm tra định dạng CSV/Excel và sheet Index.")
            history = append_new(history, new)
            added = int(len(new))
        available_end = history.index[-1]
        history = apply_cutoff(history, cutoff)
        table, mu, effective = state.forecast(history)
        table = table.copy()
        table["Family"] = table.Model.map(FAMILIES)
        return {
            "rows": records(table),
            "mu": float(mu),
            "cutoff": effective,
            "requested_cutoff": cutoff or None,
            "base_end": f"{base_end:%Y-%m-%d}",
            "available_end": f"{available_end:%Y-%m-%d}",
            "uploaded_sessions": added,
            "sessions_used": int(len(history)),
        }

    return await run_in_threadpool(work)


@router.get("/forecast/history")
async def forecast_history(n: int = Query(60, ge=2, le=250), cutoff: str = ""):
    """T+1 forecasts for the last `n` cutoffs up to `cutoff` (each one uses only data known at that cutoff)."""

    def work():
        history = apply_cutoff(state.history, cutoff) if cutoff else state.history
        items = []
        for day in state.recent_cutoffs(history, n):
            table, mu, effective = state.forecast(history.loc[:day])
            items.append({"cutoff": effective, "mu": float(mu),
                          "rows": [[r["Model"], r["Sigma"], r["Baseline"], r["Residual"], r["Lambda"]] for r in records(table)]})
        return {"columns": ["Model", "Sigma", "Baseline", "Residual", "Lambda"], "items": items}

    return await run_in_threadpool(work)


@lru_cache(maxsize=1)
def journey_dates():
    """A handful of Test sessions that tell different stories, for the Methodology demo."""
    df = test_frame()
    var99 = historical_var(df, "GRU-FIAPARCH", 0.01, min_sigma())
    picks = [
        (df.Date.iloc[-1], "Phiên cuối tập Test"),
        (df.loc[df.Actual_Return.idxmin(), "Date"], "Phiên giảm mạnh nhất"),
        (df.loc[df.Sigma_Target.idxmax(), "Date"], "Biến động thực tế cao nhất"),
        (var99.loc[var99.Violation, "Date"].iloc[-1], "Một phiên vi phạm VaR 99% (GRU-FIAPARCH)"),
        (df.loc[(df.Sigma_Target - df.Sigma_Target.median()).abs().idxmin(), "Date"], "Một phiên bình thường"),
        (df.Date.iloc[0], "Phiên đầu tập Test"),
    ]
    seen, out = set(), []
    for day, label in picks:
        key = f"{day:%Y-%m-%d}"
        if key not in seen:
            seen.add(key)
            out.append({"date": key, "label": label})
    return out


@router.get("/journey/dates")
def journey_index():
    return {"dates": journey_dates()}


@router.get("/journey")
async def journey(date: str = ""):
    """Everything the 'journey of one session' demo shows, read from the saved data and models."""

    def work():
        from app.services.prediction import make_features

        df = test_frame()
        day = parse_day(date) if date else df.Date.iloc[-1]
        match = df.loc[df.Date.eq(day)]
        if match.empty:
            raise ApiError("Ngày đã chọn không thuộc tập Test.")
        row = match.iloc[0]
        engine = state.engine
        cfg = model_config()
        base = state.base_history
        f = make_features(base, cfg["fiszeder_scale"])
        pos = f.index.get_loc(day)
        cur, prev = f.iloc[pos], f.iloc[pos - 1]
        lookback, feats = cfg["lookback"], cfg["features"]
        window = f.iloc[pos - lookback:pos][feats]
        scaled = engine.scaler.transform(window.to_numpy(dtype=np.float32))
        overnight = float(np.log(cur.Open / prev.VN_Index))
        high_low = float(np.log(cur.High / cur.Low))
        close_open = float(np.log(cur.VN_Index / cur.Open))
        models = {m: float(row[m]) for m in MODELS}
        hybrids = []
        for h in ("GRU-GARCH", "GRU-APARCH", "GRU-FIAPARCH"):
            b = h[4:]
            hybrids.append({"hybrid": h, "baseline_model": b, "baseline": float(row[b]), "value": float(row[h]),
                            "correction": float(row[h]) - float(row[b]),
                            "lambda": float(data.lambdas().set_index("Hybrid").loc[h, "Lambda"])})
        var = {}
        for conf in (95, 99):
            alpha = (100 - conf) / 100
            var[str(conf)] = {m: {"threshold": float(t.VaR_Threshold), "violation": bool(t.Violation)}
                              for m in MODELS for t in [historical_var(match, m, alpha, min_sigma()).iloc[0]]}
        return clean({
            "date": f"{day:%Y-%m-%d}", "prev_date": f"{f.index[pos - 1]:%Y-%m-%d}",
            "candle": {"open": float(cur.Open), "high": float(cur.High), "low": float(cur.Low), "close": float(cur.VN_Index),
                       "prev_close": float(prev.VN_Index), "volume": float(cur.Volume)},
            "gk": {"overnight": overnight, "high_low": high_low, "close_open": close_open,
                   "variance": float(cur.gk_variance_daily), "sigma_gk": float(cur.sigma_gk),
                   "fiszeder_scale": float(cfg["fiszeder_scale"]), "sigma_target": float(row.Sigma_Target)},
            "window": {"features": feats, "start": f"{window.index[0]:%Y-%m-%d}", "end": f"{window.index[-1]:%Y-%m-%d}",
                       "raw": [[float(v) for v in r] for r in window.to_numpy(dtype=float)],
                       "scaled": [[float(v) for v in r] for r in scaled]},
            "models": models, "hybrids": hybrids,
            "actual_return": float(row.Actual_Return), "rolling_mean": float(row.rolling_mean),
            "sigma_target": float(row.Sigma_Target), "var": var,
            "splits": {"train_end": cfg["train_end"], "validation_end": cfg["validation_end"], "test_end": cfg["test_end"]},
        })

    return await run_in_threadpool(work)


@router.post("/forecast/var", response_model=ForecastVarResponse)
def forecast_var(body: ForecastVarRequest):
    from app.services.prediction import calculate_var

    threshold, money = calculate_var(body.sigma, body.mu, body.capital, body.confidence / 100)
    return ForecastVarResponse(threshold=float(threshold), var_vnd=float(money), confidence=body.confidence)


def split_source(text):
    """format_answer appends '_Nguồn: ..._' as its last paragraph; return (body, [source])."""
    marker = "\n\n_Nguồn: "
    if marker in text and text.endswith("_"):
        body, src = text.rsplit(marker, 1)
        return body, [src[:-1]]
    return text, []


@router.post("/assistant", response_model=AssistantResponse)
async def assistant(body: AssistantRequest):
    if body.mode == "llm":
        if not config.OPENAI_API_KEY:
            raise ApiError("Chế độ AI chưa được bật: máy chủ không có OPENAI_API_KEY trong file .env.")
        if not body.consent:
            raise ApiError("Cần đồng ý gửi câu hỏi và kết quả công cụ tới OpenAI trước khi dùng chế độ AI.")

    def work():
        from app.services.assistant import ResearchTools, format_answer, route

        history = apply_cutoff(state.history, body.cutoff)
        effective = f"{history.index[-1]:%Y-%m-%d}"
        research = ResearchTools(config.ROOT, lambda: state.forecast(history))
        defaults = dict(model=body.model, confidence=body.confidence, capital=body.capital,
                        split=body.split, metric=body.metric, cutoff=effective)
        if body.mode == "llm":
            from app.services.assistant_llm import ask_llm

            turns = [t.model_dump() for t in body.chat_history]
            try:
                answer, evidence = ask_llm(config.OPENAI_API_KEY, config.OPENAI_MODEL, body.question, research, defaults, turns)
            except Exception as exc:  # never echo upstream text: it may contain credentials
                raise ApiError(f"Không thể xử lý ({type(exc).__name__}). Kiểm tra kết nối, quota hoặc tên mô hình API.", 502)
            sources = list(dict.fromkeys(e.get("source", "") for e in evidence if isinstance(e, dict) and e.get("source")))
            return dict(answer=answer, sources=sources, evidence=clean(evidence), mode="llm", cutoff=effective, understood=True)
        args = route(body.question, body.model, body.confidence, body.capital, body.split, body.metric)
        if args is None:
            return dict(answer=OFFLINE_FALLBACK, sources=[], evidence=[], mode="offline", cutoff=effective, understood=False)
        result = research.run(**args)
        text, sources = split_source(format_answer(result))
        return dict(answer=text, sources=sources, evidence=clean([result]), mode="offline", cutoff=effective, understood=True)

    return await run_in_threadpool(work)
