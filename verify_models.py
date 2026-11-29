from pathlib import Path
import numpy as np
import pandas as pd
from core.prediction import PredictionEngine, normalize_market

ROOT = Path(__file__).resolve().parent
history = normalize_market(pd.read_csv(ROOT/'data/market_data.csv'))
reference = pd.read_csv(ROOT/'results/test_predictions.csv',parse_dates=['Date']).set_index('Date')
engine = PredictionEngine(ROOT/'models')
actual = engine.replay(history,reference.index)
error = (actual-reference[engine.names]).abs()
print('Maximum absolute error (decimal sigma):')
print(error.max().to_string())
np.testing.assert_allclose(actual.to_numpy(), reference[engine.names].to_numpy(), atol=1e-7,rtol=0)
# Confirm T+1 from a truncated history matches the first/last Test forecast.
for d in [reference.index[0], reference.index[-1]]:
    one,_ = engine.forecast(history.loc[history.index<d])
    np.testing.assert_allclose(one.Sigma,reference.loc[d,engine.names].to_numpy(dtype=float),atol=1e-7,rtol=0)
print(f'PASS: {len(reference)} sessions, {len(engine.names)} models; two truncated-history checks.')
forecast,mu=engine.forecast(history)
print(f'Next trading session after {history.index[-1].date()} (not a live forecast)')
print(forecast.to_string(index=False))
print('Rolling mean:',mu)
