"""Validate the UI data contract without starting Streamlit or running inference."""
import numpy as np
from core import dashboard as d

market,pred,scores,bt,dm,lam=d.market(),d.predictions(),d.scores(),d.backtest(),d.dm(),d.lambdas()
assert len(market)==3992 and len(pred)==390
assert pred.Date.isin(market.Date).all()
assert set(lam.Hybrid)=={m for m in d.MODELS if m.startswith('GRU-')}
assert np.allclose(lam.Lambda,1.), 'Expected Lambda=1 original thesis artifacts'
for m in d.MODELS:
    row=scores.loc[(scores.Set=='Test') & (scores.Model==m)]
    assert len(row)==1
    error=pred[m]-pred.Sigma_Target
    assert np.isclose(row.iloc[0].MSE,(error**2).mean(),rtol=1e-6,atol=1e-12)
    assert np.isclose(row.iloc[0].MAE,error.abs().mean(),rtol=1e-6,atol=1e-12)
    assert len(bt.loc[(bt.Model==m)&np.isclose(bt.alpha,.01)])==1
    assert len(bt.loc[(bt.Model==m)&np.isclose(bt.alpha,.05)])==1
print('PASS: UI data, 8 models, 390 Test forecasts, Lambda=1, MSE/MAE match.')
if 'Metric' not in dm.columns:
    print('NOTE: DM file has no Metric column; UI displays source as-is.')
