"""Smoke tests for every JSON endpoint and HTML page."""
import io
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import ROOT
from app.main import app

MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]
PAGES = ["/", "/market", "/methodology", "/forecast", "/historical", "/risk", "/evaluation", "/assistant"]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def strict_json(response):
    """Parse with NaN rejected, so any non-finite value fails the test."""
    return json.loads(response.text, parse_constant=lambda c: pytest.fail(f"non-finite JSON value {c}"))


@pytest.mark.parametrize("path", PAGES)
def test_pages_render(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "VN-Risk AI" in r.text
    assert "Không phải khuyến nghị đầu tư" in r.text


def test_unknown_page_and_api(client):
    assert client.get("/khong-co").status_code == 404
    r = client.get("/api/khong-co")
    assert r.status_code == 404 and "error" in r.json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert {"ready", "loading", "versions"} <= body.keys()
    assert body["versions"]["keras"] == "3.13.2"


def test_meta(client):
    body = strict_json(client.get("/api/meta"))
    assert body["models"] == MODELS
    assert body["data_end"] == "2025-12-31"
    assert body["splits"]["test_sessions"] == 390
    assert body["splits"]["validation_end"] == "2024-06-13"
    assert isinstance(body["llm_available"], bool)
    assert all(l["Lambda"] == 1.0 for l in body["lambdas"])


def test_overview(client):
    body = strict_json(client.get("/api/overview"))
    assert body["best_test_mse"]["model"] == "GRU"
    assert body["dm_summary"] == {"hybrid_beats_baseline": 3, "hybrid_total": 3, "gru_beats_hybrid": 0, "gru_total": 3}
    assert body["series"]


@pytest.mark.parametrize("rng", ["1y", "3y", "all"])
def test_market(client, rng):
    from app.api.state import state

    body = strict_json(client.get(f"/api/market?range={rng}"))
    assert body["rows"][-1]["Date"] == f"{state.history.index[-1]:%Y-%m-%d}"
    if rng == "all":
        assert len(body["rows"]) == len(state.history)  # research data + appended sessions
        base_rows = {r["Date"]: r for r in body["rows"][:3992]}
        assert base_rows["2025-12-31"]["VN_Index"] == 1784.49


def test_market_bad_range(client):
    assert client.get("/api/market?range=5y").status_code == 422


def test_historical(client):
    body = strict_json(client.get("/api/historical"))
    assert body["test_sessions"] == 390 and body["test_end"] == "2025-12-31"
    assert len(body["rows"]) == 390 + body["live_sessions"] and body["end"] == body["data_end"]
    assert body["models"] == MODELS
    test = strict_json(client.get(f"/api/historical?start={body['test_start']}&end={body['test_end']}"))
    assert len(test["rows"]) == 390
    saved = pd.read_csv(ROOT / "results/model_scores.csv").query("Set == 'Test'").set_index("Model")
    for row in test["errors"]:
        assert np.isclose(row["MSE"], saved.loc[row["Model"], "MSE"], rtol=1e-6)
    window = strict_json(client.get("/api/historical?models=GRU,GARCH&start=2025-01-01&end=2025-03-31"))
    assert window["models"] == ["GRU", "GARCH"] and 0 < len(window["rows"]) < 390
    assert client.get("/api/historical?models=XYZ").status_code == 422


def test_evaluation(client):
    body = strict_json(client.get("/api/evaluation"))
    assert len(body["scores"]) == 16 and len(body["backtest"]) == 16 and len(body["dm"]) == 6
    assert "Kupiec_p_Decision" in body["backtest"][0]


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("confidence", [95, 99])
def test_risk_every_model(client, model, confidence):
    r = client.get(f"/api/risk?model={model}&confidence={confidence}&capital=100000000&period=test")
    assert r.status_code == 200
    body = strict_json(r)
    assert len(body["series"]) == 390 and len(body["comparison"]) == 8 and body["scope"] == "test"
    expected = pd.read_csv(ROOT / "results/var_backtest.csv")
    alpha = (100 - confidence) / 100
    saved = expected.loc[(expected.Model == model) & np.isclose(expected.alpha, alpha)].iloc[0]
    assert body["summary"]["Hits"] == saved.Hits
    assert np.isclose(body["summary"]["Kupiec_p"], saved.Kupiec_p, rtol=1e-8)


def test_risk_nan_pvalues_serialize_as_null(client):
    """Independence/CC p-values are NaN when hits < 5; they must arrive as null, not break JSON."""
    body = strict_json(client.get("/api/risk?model=GARCH&confidence=99&period=test"))
    df = pd.read_csv(ROOT / "results/test_predictions.csv")
    assert body["summary"]["N"] == len(df)
    # Force the rule on a short window through the service to prove the serializer handles it.
    from app.api.routes import records
    from app.services.risk import compare_models, load_predictions

    short = load_predictions(ROOT / "results/test_predictions.csv").head(20)
    rows = records(compare_models(short, 0.01, 1e-5))
    assert all(r["Independence_p"] is None for r in rows)
    json.dumps(rows, allow_nan=False)


def test_risk_bad_params(client):
    assert client.get("/api/risk?model=XYZ").status_code == 422
    assert client.get("/api/risk?confidence=97").status_code == 422
    assert client.get("/api/risk?period=xyz").status_code == 422


def test_risk_periods(client):
    """all = Test rows (thesis CSV, unchanged) followed by the sessions after Test, built the same way."""
    whole = strict_json(client.get("/api/risk?model=GRU-FIAPARCH&confidence=95&capital=1"))
    test = strict_json(client.get("/api/risk?model=GRU-FIAPARCH&confidence=95&capital=1&period=test"))
    assert whole["scope"] == "all" and whole["summary"]["N"] == 390 + whole["live_sessions"]
    assert whole["series"][:390] == test["series"]
    if not whole["live_sessions"]:
        assert client.get("/api/risk?period=live").status_code == 422
        return
    live = strict_json(client.get("/api/risk?model=GRU-FIAPARCH&confidence=95&capital=1&period=live"))
    assert live["series"] == whole["series"][390:] and live["period"][0] == whole["live_start"] > whole["test_end"]
    assert whole["summary"]["Hits"] == test["summary"]["Hits"] + live["summary"]["Hits"]
    # The last session: sigma and rolling mean equal the T+1 forecast made at the previous session.
    rows = whole["series"]
    fc = strict_json(client.post("/api/forecast", data={"cutoff": rows[-2]["Date"]}))
    sigma = next(r["Sigma"] for r in fc["rows"] if r["Model"] == "GRU-FIAPARCH")
    assert np.isclose(rows[-1]["Sigma"], sigma, rtol=0, atol=1e-7)
    assert np.isclose(rows[-1]["rolling_mean"], fc["mu"], rtol=0, atol=1e-15)


def test_risk_hybrid(client):
    body = strict_json(client.get("/api/risk/hybrid?hybrid=GRU-FIAPARCH"))
    assert body["date"] == body["data_end"] and body["lambda"] == 1.0
    assert len(body["dates"]) == 390 + body["live_sessions"]
    assert np.isclose(body["baseline"] + body["correction"], body["value"])
    other = strict_json(client.get("/api/risk/hybrid?hybrid=GRU-GARCH&date=2025-01-02"))
    assert other["date"] == "2025-01-02"
    assert client.get("/api/risk/hybrid?date=2020-01-01").status_code == 422


def test_risk_export(client):
    r = client.get("/api/risk/export?model=GRU&confidence=95&period=test")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith(b"\xef\xbb\xbf")
    assert len(r.content.decode("utf-8-sig").strip().splitlines()) == 391


def test_forecast_default(client):
    from app.api.state import state

    body = strict_json(client.post("/api/forecast"))
    assert body["cutoff"] == f"{state.history.index[-1]:%Y-%m-%d}"  # base data plus data/updates
    assert [r["Model"] for r in body["rows"]] == MODELS
    # Same numbers as the engine run directly (scripts/verify.py output).
    from app.api.state import state

    table, mu = state.engine.forecast(state.history)
    assert np.allclose([r["Sigma"] for r in body["rows"]], table.Sigma.to_numpy(), atol=1e-12)
    assert np.isclose(body["mu"], mu)


def test_forecast_cutoff(client):
    body = strict_json(client.post("/api/forecast", data={"cutoff": "2025-06-01"}))
    assert body["cutoff"] == "2025-05-30"  # last session on or before the cutoff
    assert client.post("/api/forecast", data={"cutoff": "2020-01-01"}).status_code == 422
    assert client.post("/api/forecast", data={"cutoff": "abc"}).status_code == 422


def _upload(client, text, name="new.csv"):
    return client.post("/api/forecast", files={"file": (name, io.BytesIO(text.encode("utf-8")), "text/csv")})


def test_forecast_upload_valid(client):
    from app.api.state import state

    c = float(state.history.VN_Index.iloc[-1])
    day = state.history.index[-1] + pd.offsets.BDay(1)
    csv = f"Date,VN_Index,Open,High,Low,Volume\n{day:%Y-%m-%d},{c * 1.003:.2f},{c:.2f},{c * 1.006:.2f},{c * 0.997:.2f},610.5M\n"
    r = _upload(client, csv)
    assert r.status_code == 200, r.text
    body = strict_json(r)
    assert body["uploaded_sessions"] == 1 and body["cutoff"] == f"{day:%Y-%m-%d}"
    assert len(body["rows"]) == 8


@pytest.mark.parametrize("csv,name", [
    ("Date,VN_Index\n2026-01-02,1790\n", "missing.csv"),                                            # missing columns
    ("Date,VN_Index,Open,High,Low,Volume\n2025-12-31,1790,1784,1795,1780,600M\n", "old.csv"),        # overlaps base data
    ("Date,VN_Index,Open,High,Low,Volume\n2099-01-02,1790,1784,1770,1780,600M\n", "badhl.csv"),      # High < Low
    ("anything", "notes.txt"),                                                                       # wrong extension
])
def test_forecast_upload_invalid(client, csv, name):
    r = _upload(client, csv, name)
    assert r.status_code == 422
    assert r.json()["error"]


def test_forecast_var(client):
    from app.services.prediction import calculate_var

    r = client.post("/api/forecast/var", json={"sigma": 0.0115, "mu": 0.0008, "capital": 5e8, "confidence": 99})
    body = r.json()
    q, v = calculate_var(0.0115, 0.0008, 5e8, 0.99)
    assert np.isclose(body["threshold"], q) and np.isclose(body["var_vnd"], v)
    assert client.post("/api/forecast/var", json={"sigma": -1, "mu": 0, "capital": 1, "confidence": 99}).status_code == 422


def test_assistant_offline(client):
    body = strict_json(client.post("/api/assistant", json={"question": "Mô hình nào có MSE tốt nhất trên Test?"}))
    assert body["understood"] and "GRU" in body["answer"]
    assert body["sources"] == ["results/model_scores.csv"]
    body = strict_json(client.post("/api/assistant", json={"question": "So sánh backtesting VaR 99% của FIAPARCH và GRU"}))
    assert body["understood"]
    refused = client.post("/api/assistant", json={"question": "Nên mua VN-Index hôm nay không?"}).json()
    assert refused["understood"] is False


def test_assistant_llm_requires_key_and_consent(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    assert client.post("/api/assistant", json={"question": "x", "mode": "llm", "consent": True}).status_code == 422
    monkeypatch.setattr(config, "OPENAI_API_KEY", "dummy")
    assert client.post("/api/assistant", json={"question": "x", "mode": "llm", "consent": False}).status_code == 422


def test_forecast_history(client):
    body = strict_json(client.get("/api/forecast/history?n=5"))
    assert len(body["items"]) == 5
    last = strict_json(client.post("/api/forecast"))
    assert body["items"][-1]["cutoff"] == last["cutoff"]
    assert [r[1] for r in body["items"][-1]["rows"]] == [r["Sigma"] for r in last["rows"]]
    past = strict_json(client.get("/api/forecast/history?n=3&cutoff=2025-06-01"))
    assert past["items"][-1]["cutoff"] == "2025-05-30"
    assert client.get("/api/forecast/history?cutoff=2020-01-01").status_code == 422


def test_journey(client):
    import math

    dates = strict_json(client.get("/api/journey/dates"))["dates"]
    assert dates and dates[0]["date"] == "2025-12-31"
    for d in dates:
        j = strict_json(client.get(f"/api/journey?date={d['date']}"))
        gk = j["gk"]
        v = gk["overnight"] ** 2 + 0.5 * gk["high_low"] ** 2 - (2 * math.log(2) - 1) * gk["close_open"] ** 2
        assert math.isclose(v, gk["variance"], rel_tol=1e-9, abs_tol=1e-15)
        assert math.isclose(gk["fiszeder_scale"] * gk["sigma_gk"], j["sigma_target"], rel_tol=1e-9)
        assert len(j["window"]["scaled"]) == 60 and len(j["window"]["scaled"][0]) == 8
        saved = pd.read_csv(ROOT / "results/test_predictions.csv").set_index("Date").loc[d["date"]]
        assert all(math.isclose(j["models"][m], saved[m], rel_tol=1e-12) for m in MODELS)
    assert client.get("/api/journey?date=2020-01-01").status_code == 422
