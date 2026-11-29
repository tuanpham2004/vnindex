"""Fetch new VN-Index sessions into data/updates/vnindex_updates.csv (used by GitHub Actions).

Usage: python scripts/update_prices.py [--no-forecast-check]
Writes `changed`, `added` and `end` to $GITHUB_OUTPUT when running inside GitHub Actions.
Never touches data/market_data.csv or the saved models.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("KERAS_BACKEND", "torch")

import numpy as np

from app.config import MODEL_DIR
from app.services import market_updates as mu


def forecast_check(history):
    """Refuse to save data that would make the saved models produce non-finite forecasts."""
    from app.services.prediction import PredictionEngine

    table, mu_value = PredictionEngine(MODEL_DIR).forecast(history)
    if not np.isfinite(table.Sigma).all() or not np.isfinite(mu_value):
        raise ValueError("Dự báo với dữ liệu mới không hữu hạn; không lưu.")
    print(f"Forecast check OK for the session after {history.index[-1]:%Y-%m-%d}:")
    print(table[["Model", "Sigma"]].to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-forecast-check", action="store_true", help="skip the model sanity check")
    args = parser.parse_args()
    summary = mu.update(check_forecast=None if args.no_forecast_check else forecast_check)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if summary['added'] else 'false'}\n")
            fh.write(f"added={summary['added']}\n")
            fh.write(f"end={summary['end']}\n")


if __name__ == "__main__":
    main()
