"""Historical, out-of-sample VaR analysis matching the thesis notebook."""
from statistics import NormalDist
import numpy as np
import pandas as pd
from scipy import stats
from scipy.special import xlogy

MODELS = ('GARCH','APARCH','FIAPARCH','LSTM','GRU','GRU-APARCH','GRU-GARCH','GRU-FIAPARCH')
P_COLS = ['Binomial_p','Kupiec_p','Independence_p','Conditional_Coverage_p']


def load_predictions(path):
    df = pd.read_csv(path, parse_dates=['Date']).sort_values('Date').reset_index(drop=True)
    required = ['Date','Actual_Return','Sigma_Target','rolling_mean',*MODELS]
    if not set(required).issubset(df.columns):
        raise ValueError(f'Thiếu cột: {sorted(set(required)-set(df.columns))}')
    if df.empty or df.Date.isna().any() or df.Date.duplicated().any():
        raise ValueError('Ngày Test thiếu, trùng hoặc không hợp lệ.')
    if 'Split' in df and not df.Split.eq('Test').all():
        raise ValueError('File phải chỉ chứa tập Test.')
    if not np.isfinite(df[required[1:]].to_numpy(dtype=float)).all():
        raise ValueError('Dữ liệu Test có giá trị không hữu hạn.')
    return df


def historical_var(df, model, alpha, min_sigma, capital=0):
    if model not in MODELS or not 0 < alpha < 1 or not np.isfinite(capital) or capital < 0 or not 0 < min_sigma:
        raise ValueError('Tham số VaR không hợp lệ.')
    out = df[['Date','Actual_Return','rolling_mean']].copy()
    out['Sigma'] = np.maximum(df[model].to_numpy(dtype=float), min_sigma)
    out['VaR_Threshold'] = out.rolling_mean + NormalDist().inv_cdf(alpha)*out.Sigma
    out['Violation'] = out.Actual_Return < out.VaR_Threshold
    out['VaR_VND'] = capital*np.maximum(0.,-np.expm1(out.VaR_Threshold))
    out['Actual_Loss_VND'] = -capital*np.expm1(out.Actual_Return)
    return out


def backtest_metrics(hits, alpha):
    z=np.asarray(hits,dtype=int); n=len(z); k=int(z.sum())
    if n == 0 or not np.isin(z,[0,1]).all() or not 0 < alpha < 1:
        raise ValueError('Chuỗi vi phạm hoặc alpha không hợp lệ.')
    ph=k/n
    ll0=xlogy(k,alpha)+xlogy(n-k,1-alpha)
    ll1=xlogy(k,ph)+xlogy(n-k,1-ph)
    lr_uc=max(0.,float(2*(ll1-ll0)))
    p_uc=float(stats.chi2.sf(lr_uc,1))
    p_ind=p_cc=float('nan')
    # Match notebook's minimum sample/violation rule.
    if n>=30 and k>=5:
        a,b=z[:-1],z[1:]
        n00,n01,n10,n11=[int(((a==i)&(b==j)).sum()) for i,j in [(0,0),(0,1),(1,0),(1,1)]]
        p01=n01/max(n00+n01,1); p11=n11/max(n10+n11,1); p=(n01+n11)/max(n-1,1)
        ll_alt=xlogy(n00,1-p01)+xlogy(n01,p01)+xlogy(n10,1-p11)+xlogy(n11,p11)
        ll_null=xlogy(n00+n10,1-p)+xlogy(n01+n11,p)
        lr_ind=max(0.,float(2*(ll_alt-ll_null)))
        p_ind=float(stats.chi2.sf(lr_ind,1))
        p_cc=float(stats.chi2.sf(lr_uc+lr_ind,2))
    return dict(N=n,Hits=k,Expected_Hits=n*alpha,Hit_Rate=k/n,
                Binomial_p=float(stats.binomtest(k,n,alpha).pvalue),Kupiec_p=p_uc,
                Independence_p=p_ind,Conditional_Coverage_p=p_cc)


def compare_models(df, alpha, min_sigma):
    return pd.DataFrame([{'Model':m,'alpha':alpha,**backtest_metrics(historical_var(df,m,alpha,min_sigma).Violation,alpha)} for m in MODELS])


def test_decision(p, level=.05):
    if not np.isfinite(p):
        return 'Không đủ điều kiện'
    return 'Bác bỏ H0' if p < level else 'Không bác bỏ H0'
