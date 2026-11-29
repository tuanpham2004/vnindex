"""Verification of the saved thesis artifacts and the inference/risk/assistant services.

Usage: python scripts/verify.py [--models] [--risk] [--assistant] [--data]
With no flag, every check runs. Exit code is non-zero on the first failure.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("KERAS_BACKEND", "torch")

import numpy as np
import pandas as pd

from app.config import MODEL_DIR, ROOT

REPLAY_ATOL = 1e-7


def check_models(engine=None):
    """Replay the Test period and compare with results/test_predictions.csv (atol 1e-7)."""
    from app.services.prediction import PredictionEngine, normalize_market

    history = normalize_market(pd.read_csv(ROOT / "data/market_data.csv"))
    reference = pd.read_csv(ROOT / "results/test_predictions.csv", parse_dates=["Date"]).set_index("Date")
    engine = engine or PredictionEngine(MODEL_DIR)
    actual = engine.replay(history, reference.index)
    error = (actual - reference[engine.names]).abs()
    print("Maximum absolute error (decimal sigma):")
    print(error.max().to_string())
    np.testing.assert_allclose(actual.to_numpy(), reference[engine.names].to_numpy(), atol=REPLAY_ATOL, rtol=0)
    # T+1 from a truncated history must match the first/last Test forecast.
    for d in [reference.index[0], reference.index[-1]]:
        one, _ = engine.forecast(history.loc[history.index < d])
        np.testing.assert_allclose(one.Sigma, reference.loc[d, engine.names].to_numpy(dtype=float), atol=REPLAY_ATOL, rtol=0)
    print(f"PASS: {len(reference)} sessions, {len(engine.names)} models; two truncated-history checks.")
    forecast, mu = engine.forecast(history)
    print(f"Next trading session after {history.index[-1].date()} (not a live forecast)")
    print(forecast.to_string(index=False))
    print("Rolling mean:", mu)
    return float(error.max().max())


def check_risk():
    """Recompute VaR backtests and compare with results/var_backtest.csv."""
    from app.services.risk import compare_models, load_predictions

    pred = load_predictions(ROOT / "results/test_predictions.csv")
    minimum = json.loads((ROOT / "models/model_config.json").read_text())["min_sigma"]
    expected = pd.read_csv(ROOT / "results/var_backtest.csv").set_index(["Model", "alpha"]).sort_index()
    actual = pd.concat([compare_models(pred, a, minimum) for a in [.01, .05]], ignore_index=True).set_index(["Model", "alpha"]).sort_index()
    assert actual.index.equals(expected.index), "FAIL: different models or alpha levels"
    for col in actual.columns:
        np.testing.assert_allclose(actual[col], expected[col], atol=1e-10, rtol=1e-8, equal_nan=True, err_msg=col)
    print(actual[["N", "Hits", "Expected_Hits", "Kupiec_p"]].to_string())
    print(f"PASS: {len(actual)} model/confidence combinations; {len(pred)} Test sessions; all backtest metrics match.")


def check_assistant():
    """Run the offline assistant on the reference questions."""
    from app.services.assistant import ResearchTools, format_answer, route
    from app.services.prediction import calculate_var

    r = ResearchTools(ROOT)
    queries = ["Mô hình nào có MSE tốt nhất trên Test?", "Volatility T+1 của GRU-FIAPARCH là bao nhiêu?",
               "VaR 99% của GRU-FIAPARCH với vốn 500 triệu là bao nhiêu?", "So sánh backtesting VaR 99% của FIAPARCH và GRU",
               "Residual và Lambda trong Hybrid có ý nghĩa gì?", "Kết quả kiểm định Diebold-Mariano và Holm?", "Lambda bằng bao nhiêu?"]
    f = r.forecast()
    r.forecast_loader = lambda: f  # reuse one inference across queries
    results = []
    for q in queries:
        args = route(q)
        assert args is not None, q
        d = r.run(**args)
        assert format_answer(d)
        results.append(d)
        print("PASS:", d["topic"])
    assert results[0]["rows"][0]["Model"] == "GRU"
    assert all(x["Lambda"] == 1 for x in results[-1]["lambdas"])
    assert results[2]["capital"] == 500_000_000
    row = results[2]["rows"][0]
    q, v = calculate_var(row["Sigma"], results[2]["mu"], 500_000_000, .99)
    assert math.isclose(row["VaR_Threshold"], q, abs_tol=1e-12)
    assert math.isclose(row["VaR_VND"], v, abs_tol=1e-5)
    fi = next(x for x in results[3]["rows"] if x["Model"] == "FIAPARCH")
    assert fi["Hits"] == 6
    assert route("Nên mua VN-Index hôm nay không?") is None
    print("PASS: 7 local queries; Lambda=1; VaR and backtest match; live/trading query rejected.")


def check_data():
    """Validate the data contract of the saved CSV artifacts."""
    from app.services import data as d

    market, pred, scores, bt, dm, lam = d.market(), d.predictions(), d.scores(), d.backtest(), d.dm(), d.lambdas()
    assert len(market) == 3992 and len(pred) == 390
    assert pred.Date.isin(market.Date).all()
    assert set(lam.Hybrid) == {m for m in d.MODELS if m.startswith("GRU-")}
    assert np.allclose(lam.Lambda, 1.), "Expected Lambda=1 original thesis artifacts"
    for m in d.MODELS:
        row = scores.loc[(scores.Set == "Test") & (scores.Model == m)]
        assert len(row) == 1
        error = pred[m] - pred.Sigma_Target
        assert np.isclose(row.iloc[0].MSE, (error**2).mean(), rtol=1e-6, atol=1e-12)
        assert np.isclose(row.iloc[0].MAE, error.abs().mean(), rtol=1e-6, atol=1e-12)
        assert len(bt.loc[(bt.Model == m) & np.isclose(bt.alpha, .01)]) == 1
        assert len(bt.loc[(bt.Model == m) & np.isclose(bt.alpha, .05)]) == 1
    print("PASS: data contract, 8 models, 390 Test forecasts, Lambda=1, MSE/MAE match.")
    if "Metric" not in dm.columns:
        print("NOTE: DM file has no Metric column; UI displays source as-is.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("models", "risk", "assistant", "data"):
        parser.add_argument(f"--{name}", action="store_true")
    args = parser.parse_args()
    selected = [n for n in ("data", "risk", "models", "assistant") if getattr(args, n)] or ["data", "risk", "models", "assistant"]
    for name in selected:
        print(f"\n===== {name} =====")
        globals()[f"check_{name}"]()
    print("\nALL CHECKS PASSED:", ", ".join(selected))


if __name__ == "__main__":
    main()
