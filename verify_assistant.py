from pathlib import Path
import math
import pandas as pd
from core.assistant import ResearchTools, route, format_answer
from core.prediction import calculate_var
ROOT=Path(__file__).resolve().parent
r=ResearchTools(ROOT)
queries=['Mô hình nào có MSE tốt nhất trên Test?','Volatility T+1 của GRU-FIAPARCH là bao nhiêu?','VaR 99% của GRU-FIAPARCH với vốn 500 triệu là bao nhiêu?','So sánh backtesting VaR 99% của FIAPARCH và GRU','Residual và Lambda trong Hybrid có ý nghĩa gì?','Kết quả kiểm định Diebold-Mariano và Holm?','Lambda bằng bao nhiêu?']
# Reuse actual inference across queries.
f=r.forecast(); r.forecast_loader=lambda:f
results=[]
for q in queries:
    args=route(q); assert args is not None,q
    d=r.run(**args); assert format_answer(d); results.append(d)
    print('PASS:',d['topic'])
assert results[0]['rows'][0]['Model']=='GRU'
assert all(x['Lambda']==1 for x in results[-1]['lambdas'])
assert results[2]['capital']==500_000_000
row=results[2]['rows'][0]
q,v=calculate_var(row['Sigma'],results[2]['mu'],500_000_000,.99)
assert math.isclose(row['VaR_Threshold'],q,abs_tol=1e-12)
assert math.isclose(row['VaR_VND'],v,abs_tol=1e-5)
fi=next(x for x in results[3]['rows'] if x['Model']=='FIAPARCH'); assert fi['Hits']==6
assert route('Nên mua VN-Index hôm nay không?') is None
print('PASS: 7 local queries; Lambda=1; VaR and backtest match; live/trading query rejected.')
