"""Price-update pipeline: harmonisation, validation and the data API (no network)."""
from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.services import market_updates as mu

VN = mu.VN_TZ


@pytest.fixture(scope="module")
def base():
    return mu.load_base()


def fake_source(base, new_days=3, close_shift=0.0):
    """Source bars: last 8 base sessions (overlap) + `new_days` new ones, source conventions."""
    tail = base.iloc[-8:]
    rows = [{"Date": d, "Close": r.VN_Index + close_shift, "Open": r.VN_Index * 1.001, "High": r.High, "Low": r.Low * 1.002,
             "Volume": r.Volume + 4321} for d, r in tail.iterrows()]
    day, close = base.index[-1], float(base.VN_Index.iloc[-1])
    for i in range(new_days):
        day = day + pd.offsets.BDay(1)
        close *= 1.004
        rows.append({"Date": day, "Close": close, "Open": close * 0.998, "High": close * 1.003, "Low": close * 0.995, "Volume": 6.1234e8})
    frame = pd.DataFrame(rows)

    def fetch(start, end):
        return frame.loc[(frame.Date >= pd.Timestamp(start)) & (frame.Date <= pd.Timestamp(end))].reset_index(drop=True)
    return fetch, frame


def test_harmonize_convention():
    raw = pd.DataFrame({"Date": pd.to_datetime(["2026-01-05", "2026-01-06"]), "Close": [101.0, 99.0],
                        "Open": [100.5, 101.5], "High": [101.5, 101.2], "Low": [100.2, 98.5], "Volume": [123_456_789, 98_765]})
    h = mu.harmonize(raw, previous_close=100.0)
    assert list(h.Open) == [100.0, 101.0]                      # open = previous close
    assert list(h.High) == [101.5, 101.2] and list(h.Low) == [100.0, 98.5]
    assert list(h.Volume) == [123_460_000.0, 100_000.0]       # rounded to 10,000
    assert (h.High >= h[["Open", "VN_Index", "Low"]].max(axis=1)).all()


def test_drop_unfinished_session():
    frame = pd.DataFrame({"Date": pd.to_datetime(["2026-11-26", "2026-11-27"])})
    assert len(mu.drop_unfinished_session(frame, datetime(2026, 11, 27, 14, 0, tzinfo=VN))) == 1
    assert len(mu.drop_unfinished_session(frame, datetime(2026, 11, 27, 16, 0, tzinfo=VN))) == 2


def test_update_appends_and_is_idempotent(tmp_path, base):
    fetch, frame = fake_source(base)
    path = tmp_path / "updates.csv"
    now = datetime(2099, 1, 1, 17, 0, tzinfo=VN)
    first = mu.update(base=base, path=path, now=now, fetch=fetch)
    assert first["added"] == 3 and path.exists()
    merged = mu.merge_history(base, mu.read_updates(path))
    assert len(merged) == len(base) + 3
    pd.testing.assert_frame_equal(merged.iloc[: len(base)], base)   # base data untouched
    again = mu.update(base=base, path=path, now=now, fetch=fetch)
    assert again["added"] == 0 and len(mu.read_updates(path)) == 3


def test_update_refuses_mismatched_source(tmp_path, base):
    fetch, _ = fake_source(base, close_shift=5.0)
    with pytest.raises(ValueError):
        mu.update(base=base, path=tmp_path / "u.csv", now=datetime(2099, 1, 1, 17, tzinfo=VN), fetch=fetch)
    assert not (tmp_path / "u.csv").exists()


def test_update_runs_forecast_check(tmp_path, base):
    fetch, _ = fake_source(base, new_days=1)
    seen = []
    mu.update(base=base, path=tmp_path / "u.csv", now=datetime(2099, 1, 1, 17, tzinfo=VN), fetch=fetch,
              check_forecast=lambda h: seen.append(len(h)))
    assert seen == [len(base) + 1]


def test_committed_updates_file_is_valid(base):
    if not mu.UPDATES_CSV.exists():
        pytest.skip("no committed updates")
    stored = mu.read_updates()
    merged = mu.merge_history(base, stored)
    assert merged.index[: len(base)].equals(base.index)
    assert np.isfinite(merged.to_numpy(dtype=float)).all()


def test_data_status_and_refresh_without_token(monkeypatch):
    from app import config
    from app.main import app

    monkeypatch.setattr(config, "GITHUB_DISPATCH_TOKEN", "")
    with TestClient(app) as c:
        status = c.get("/api/data/status").json()
        assert status["base_end"] == "2025-12-31" and status["dispatch_available"] is False
        assert status["history_end"] >= status["base_end"]
        r = c.post("/api/data/refresh")
        assert r.status_code == 422 and "GITHUB_DISPATCH_TOKEN" in r.json()["error"]
