"""Read-only data helpers for the presentation layer; no inference changes."""
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODELS = ['GARCH','APARCH','FIAPARCH','LSTM','GRU','GRU-APARCH','GRU-GARCH','GRU-FIAPARCH']
COLORS = {'GARCH':'#60A5FA','APARCH':'#93C5FD','FIAPARCH':'#38BDF8','LSTM':'#34D399','GRU':'#2DD4BF','GRU-APARCH':'#C084FC','GRU-GARCH':'#A78BFA','GRU-FIAPARCH':'#E879F9','Sigma_Target':'#CBD5E1'}


def load_csv(relative, required, date=False):
    path = ROOT / relative
    df = pd.read_csv(path, parse_dates=['Date'] if date else None)
    missing = set(required) - set(df.columns)
    if missing or df.empty:
        raise ValueError(f'{path.name}: dữ liệu rỗng hoặc thiếu cột {sorted(missing)}')
    if date:
        if df.Date.isna().any() or df.Date.duplicated().any():
            raise ValueError(f'{path.name}: ngày không hợp lệ hoặc trùng lặp')
        df = df.sort_values('Date').reset_index(drop=True)
    return df


def market():
    return load_csv('data/market_data.csv', ['Date','VN_Index','Open','High','Low','Volume','r','sigma_target'], True)


def predictions():
    return load_csv('results/test_predictions.csv', ['Date','Sigma_Target','Actual_Return','rolling_mean',*MODELS], True)


def scores():
    return load_csv('results/model_scores.csv', ['Set','Model','MSE','MAE','N'])


def backtest():
    return load_csv('results/var_backtest.csv', ['Model','alpha','N','Hits','Expected_Hits','Hit_Rate','Binomial_p','Kupiec_p','Independence_p','Conditional_Coverage_p'])


def dm():
    return load_csv('results/dm_results.csv', [])


def lambdas():
    return load_csv('models/lambda_params.csv',['Hybrid','Lambda'])


def period(df):
    return f'{df.Date.iloc[0]:%d/%m/%Y} – {df.Date.iloc[-1]:%d/%m/%Y}'


def chart_layout(fig, **kwargs):
    fig.update_layout(margin=dict(l=12,r=12,t=42,b=16), legend=dict(orientation='h',y=-.18), hovermode='x unified', **kwargs)
    return fig
