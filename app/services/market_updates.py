"""New VN-Index sessions after the research data (no change to thesis data or models).

New sessions are stored in data/updates/vnindex_updates.csv and appended to the base
history at runtime with the thesis' own `normalize_market` / `append_new` checks.
`data/market_data.csv` is never modified.

Source: VNDirect public chart endpoint (no key). Its bars are harmonised to the
convention of the base data (Investing.com), measured on 2024-2025 overlap:
  * Close identical;
  * Open = previous close;
  * High = max(High, previous close), Low = min(Low, previous close);
  * Volume in shares, rounded to 10,000 (base precision, e.g. "592.84M").
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from app.config import DATA_DIR, MARKET_CSV

UPDATES_CSV = DATA_DIR / "updates" / "vnindex_updates.csv"
SOURCE_NAME = "VNDirect dchart (công khai, không chính thức)"
SOURCE_URL = "https://dchart-api.vndirect.com.vn/dchart/history"
COLUMNS = ["Date", "VN_Index", "Open", "High", "Low", "Volume"]
VN_TZ = timezone(timedelta(hours=7))
SESSION_FINAL_AFTER = (15, 30)  # local time after which today's bar is considered final


def fetch_vndirect(start, end, timeout=20):
    """Daily VNINDEX bars between two dates (inclusive) as Date, Close, Open, High, Low, Volume."""
    params = {
        "resolution": "D", "symbol": "VNINDEX",
        "from": int(pd.Timestamp(start).tz_localize("UTC").timestamp()),
        "to": int((pd.Timestamp(end) + pd.Timedelta(days=1)).tz_localize("UTC").timestamp()),
    }
    request = urllib.request.Request(f"{SOURCE_URL}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ConnectionError(f"Nguồn giá từ chối yêu cầu (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ConnectionError("Không kết nối được nguồn giá.") from exc
    if payload.get("s") == "no_data":
        return pd.DataFrame(columns=["Date", "Close", "Open", "High", "Low", "Volume"])
    if payload.get("s") != "ok":
        raise ValueError("Nguồn giá trả về dữ liệu không hợp lệ.")
    frame = pd.DataFrame({
        "Date": pd.to_datetime(payload["t"], unit="s").normalize(),
        "Close": payload["c"], "Open": payload["o"], "High": payload["h"], "Low": payload["l"], "Volume": payload["v"],
    })
    return frame.drop_duplicates("Date").sort_values("Date").reset_index(drop=True)


def harmonize(raw, previous_close):
    """Convert source bars to the base-data convention. `previous_close` is the close before raw's first row."""
    raw = raw.sort_values("Date").reset_index(drop=True)
    prev = raw["Close"].shift(1).fillna(previous_close).astype(float)
    out = pd.DataFrame({
        "Date": raw["Date"],
        "VN_Index": raw["Close"].astype(float).round(2),
        "Open": prev.round(2),
        "High": np.maximum(raw["High"].astype(float), prev).round(2),
        "Low": np.minimum(raw["Low"].astype(float), prev).round(2),
        "Volume": (raw["Volume"].astype(float) / 1e4).round() * 1e4,
    })
    # Keep High/Low consistent with the rounded Open/Close.
    out["High"] = out[["High", "Open", "VN_Index"]].max(axis=1)
    out["Low"] = out[["Low", "Open", "VN_Index"]].min(axis=1)
    return out


def drop_unfinished_session(frame, now=None):
    """Drop today's bar while the trading day may still be open."""
    now = now or datetime.now(VN_TZ)
    today = pd.Timestamp(now.date())
    if (now.hour, now.minute) < SESSION_FINAL_AFTER:
        return frame.loc[frame["Date"] < today]
    return frame.loc[frame["Date"] <= today]


def read_updates(path=UPDATES_CSV):
    """Raw stored update rows (may be empty)."""
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(path, parse_dates=["Date"])
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"File cập nhật thiếu cột: {sorted(missing)}")
    return df[COLUMNS].sort_values("Date").reset_index(drop=True)


def merge_history(base, updates):
    """Base history + validated updates, using the thesis' own validation."""
    from app.services.prediction import append_new, normalize_market

    if updates.empty:
        return base
    return append_new(base, normalize_market(updates))


def load_base():
    from app.services.prediction import normalize_market

    return normalize_market(pd.read_csv(MARKET_CSV))


def update(base=None, path=UPDATES_CSV, now=None, fetch=fetch_vndirect, check_forecast=None):
    """Fetch sessions after the last stored date, validate and save. Returns a summary dict."""
    base = load_base() if base is None else base
    stored = read_updates(path)
    history = merge_history(base, stored)
    last = history.index[-1]
    now = now or datetime.now(VN_TZ)

    # Overlap of ~2 weeks lets us check the source still agrees with what we already have.
    raw = fetch(last - pd.Timedelta(days=14), pd.Timestamp(now.date()))
    raw = drop_unfinished_session(raw, now)
    overlap = raw.loc[raw["Date"] <= last].set_index("Date")["Close"]
    known = history["VN_Index"].reindex(overlap.index)
    if overlap.empty or known.isna().any():
        raise ValueError("Không đối chiếu được phiên trùng với dữ liệu hiện có; dừng để tránh ghép sai.")
    if not np.allclose(overlap.to_numpy(), known.to_numpy(), atol=0.011):
        raise ValueError("Giá đóng cửa từ nguồn không khớp dữ liệu hiện có; dừng để tránh ghép sai.")

    fresh = raw.loc[raw["Date"] > last]
    summary = {"source": SOURCE_NAME, "previous_end": f"{last:%Y-%m-%d}", "added": 0,
               "end": f"{last:%Y-%m-%d}", "checked_overlap": int(len(overlap))}
    if fresh.empty:
        return summary

    new_rows = harmonize(fresh, float(history["VN_Index"].iloc[-1]))
    combined = pd.concat([stored, new_rows], ignore_index=True)
    merged = merge_history(base, combined)  # raises Vietnamese ValueError if anything is invalid
    if check_forecast is not None:
        check_forecast(merged)

    path.parent.mkdir(parents=True, exist_ok=True)
    out = combined.copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
    out.to_csv(path, index=False)
    summary.update(added=int(len(new_rows)), end=f"{merged.index[-1]:%Y-%m-%d}",
                   first_new=f"{new_rows['Date'].iloc[0]:%Y-%m-%d}")
    return summary
