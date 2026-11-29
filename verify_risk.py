from pathlib import Path
import json
import numpy as np
import pandas as pd
from core.risk import load_predictions, compare_models

root=Path(__file__).resolve().parent
pred=load_predictions(root/'results/test_predictions.csv')
minimum=json.loads((root/'models/model_config.json').read_text())['min_sigma']
expected=pd.read_csv(root/'results/var_backtest.csv').set_index(['Model','alpha']).sort_index()
actual=pd.concat([compare_models(pred,a,minimum) for a in [.01,.05]],ignore_index=True).set_index(['Model','alpha']).sort_index()
assert actual.index.equals(expected.index), 'FAIL: different models or alpha levels'
for col in actual.columns:
    np.testing.assert_allclose(actual[col],expected[col],atol=1e-10,rtol=1e-8,equal_nan=True,err_msg=col)
print(actual[['N','Hits','Expected_Hits','Kupiec_p']].to_string())
print(f'PASS: {len(actual)} model/confidence combinations; {len(pred)} Test sessions; all backtest metrics match.')
