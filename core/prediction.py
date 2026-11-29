"""Inference only. No model training. All forecasts are daily decimal sigma."""
import os
os.environ.setdefault('KERAS_BACKEND', 'torch')
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
import keras
from statistics import NormalDist

REQUIRED = ['Date', 'VN_Index', 'Open', 'High', 'Low', 'Volume']


def normalize_market(raw):
    missing = set(REQUIRED) - set(raw.columns)
    if missing:
        raise ValueError(f'Thiếu cột: {sorted(missing)}')
    df = raw[REQUIRED].copy()
    if pd.api.types.is_numeric_dtype(df['Date']):
        df['Date'] = pd.to_datetime(df['Date'], unit='D', origin='1899-12-30', errors='coerce')
    else:
        df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
    if df['Date'].isna().any() or df['Date'].duplicated().any():
        raise ValueError('Ngày giao dịch trống, sai hoặc trùng.')
    text = (df['Volume'].astype('string').str.replace('\u00a0', '', regex=False)
            .str.replace(' ', '', regex=False).str.replace(',', '', regex=False).str.upper())
    parts = text.str.extract(r'^(?P<value>[+-]?\d+(?:\.\d+)?)(?P<unit>[KMB]?)$')
    if parts.isna().any().any():
        raise ValueError('Volume không đúng định dạng K/M/B.')
    df['Volume'] = pd.to_numeric(parts['value']) * parts['unit'].map({'': 1., 'K': 1e3, 'M': 1e6, 'B': 1e9})
    for col in REQUIRED[1:5]:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.sort_values('Date').set_index('Date')
    if not np.isfinite(df.to_numpy(dtype=float)).all() or not (df > 0).all().all():
        raise ValueError('Giá/Volume phải hữu hạn và dương.')
    if not (df.High >= df[['VN_Index','Open','Low']].max(axis=1)).all() or not (df.Low <= df[['VN_Index','Open','High']].min(axis=1)).all():
        raise ValueError('High/Low không hợp lệ.')
    return df


def read_upload(file):
    if file.name.lower().endswith('.xlsx'):
        return normalize_market(pd.read_excel(file, sheet_name='Index'))
    return normalize_market(pd.read_csv(file))


def append_new(history, new):
    if new.empty or new.index.min() <= history.index.max():
        raise ValueError('Chỉ tải các phiên mới sau ngày cuối dữ liệu gốc; không trùng ngày.')
    return pd.concat([history, new]).sort_index()


def make_features(df, fiszeder_scale):
    df = df.copy()
    previous_close = df['VN_Index'].shift(1)
    df['r'] = np.log(df['VN_Index'] / previous_close)
    df['abs_r'] = df['r'].abs()
    overnight = np.log(df['Open'] / previous_close)
    high_low = np.log(df['High'] / df['Low'])
    close_open = np.log(df['VN_Index'] / df['Open'])
    gk_one_day = overnight**2 + 0.5 * high_low**2 - (2 * np.log(2) - 1) * close_open**2
    df['gk_variance_daily'] = gk_one_day.clip(lower=0)
    df['sigma_gk'] = np.sqrt(df['gk_variance_daily'])
    df['sigma_target'] = fiszeder_scale * df['sigma_gk']
    f = df.copy()
    c, h, l, vol = f['VN_Index'], f['High'], f['Low'], f['Volume']

    # True Range (TR)
    f['TR'] = np.maximum(h - l, np.maximum((h - c.shift(1)).abs(), (l - c.shift(1)).abs()))

    # EMA
    f['EMA20'] = c.ewm(span=20, adjust=False, min_periods=20).mean()
    f['EMA20_Distance'] = c / f['EMA20'] - 1.0

    # MACD
    ama12 = c.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = c.ewm(span=26, adjust=False, min_periods=26).mean()
    macd = ama12 - ema26
    f['MACD'] = macd
    signal = macd.ewm(span=9, adjust=False, min_periods=9).mean()
    f['Hist'] = (macd - signal) / c

    # RSI
    change = c.diff()
    up = change.clip(lower=0)
    down = -change.clip(upper=0)
    avg_up = up.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    avg_down = down.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = avg_up / avg_down.replace(0, np.nan)
    f['RSI14'] = 100.0 - 100.0 / (1.0 + rs)
    f.loc[(avg_down == 0) & (avg_up > 0), 'RSI14'] = 100.0
    f.loc[(avg_down == 0) & (avg_up == 0), 'RSI14'] = 50.0

    # Stochastic
    lo14, hi14 = l.rolling(14).min(), h.rolling(14).max()
    f['StochK14'] = 100.0 * (c - lo14) / (hi14 - lo14).replace(0, np.nan)

    # Bollinger Band
    mid = c.rolling(20).mean()
    sd = c.rolling(20).std(ddof=0)
    f['BB_upper'], f['BB_lower'] = mid + 2*sd, mid - 2*sd
    f['BB_PctB20'] = (c - f['BB_lower']) / (f['BB_upper'] - f['BB_lower']).replace(0, np.nan)
    f['BB_Width20'] = (f['BB_upper'] - f['BB_lower']) / mid

    f['DLog_volume'] = np.log(vol) - np.log(vol.shift(1))
    f['Log_volume'] = np.log(vol)

    return f

def econometric_paths(returns_pct, params, lag_count):
    """Output includes the extra next-session forecast. Recursion uses only prior shocks.
    Initial GARCH/APARCH state uses a 50-observation backcast; the mature
    test forecasts were verified against the notebook's arch.fix outputs.
    FIAPARCH retains the saved finite lag count during deployment.
    """
    paths = {}
    for name in ['GARCH','APARCH']:
        p = params[name]
        delta = p.get('delta', 2.0)
        eps = returns_pct - p['mu']
        shock = (np.abs(eps) - p.get('gamma[1]', 0.) * eps) ** delta
        h = np.empty(len(shock)+1)
        h[0] = np.mean(shock[:50])
        for i in range(1, len(h)):
            h[i] = p['omega'] + p['alpha[1]'] * shock[i-1] + p['beta[1]'] * h[i-1]
        paths[name] = h ** (1/delta) / 100
    p = params['FIAPARCH']
    beta, phi, d, gamma, delta = (p[k] for k in ['beta','phi','d','gamma','delta'])
    frac = np.empty(lag_count+1); frac[0] = 1.
    weights = np.empty(lag_count); previous = 1.
    for k in range(1, lag_count+1):
        frac[k] = frac[k-1]*(k-1-d)/k
        current = frac[k]-phi*frac[k-1]+beta*previous
        weights[k-1] = -current; previous = current
    if not np.isfinite(weights).all() or weights.min() < -1e-9 or weights.sum() > 1.00001:
        raise ValueError('Trọng số FIAPARCH không hợp lệ.')
    eps = returns_pct - p['mu']
    shock = (np.abs(eps)-gamma*eps)**delta
    lagged = np.r_[0., np.convolve(shock, weights, mode='full')[:len(shock)]]
    used = np.r_[0., np.cumsum(weights)][np.minimum(np.arange(len(shock)+1), lag_count)]
    h = np.maximum(p['omega']/(1-beta)+lagged+np.maximum(1-used, 0)*np.mean(shock[:50]), 1e-9)
    paths['FIAPARCH'] = h**(1/delta)/100
    return paths


class PredictionEngine:
    def __init__(self, model_dir):
        path = Path(model_dir)
        self.config = json.loads((path/'model_config.json').read_text(encoding='utf-8'))
        self.features = self.config['features']
        self.lookback = self.config['lookback']
        self.minimum = self.config['min_sigma']
        self.names = self.config['models']
        self.scaler = joblib.load(path/'feature_scaler.pkl')  # only trusted project artifacts
        p = pd.read_csv(path/'econometric_params.csv')
        self.params = {name: g.set_index('Parameter')['Value'].to_dict() for name,g in p.groupby('Model')}
        self.residual = pd.read_csv(path/'residual_params.csv').set_index('Hybrid')
        self.lambdas = pd.read_csv(path/'lambda_params.csv').set_index('Hybrid')['Lambda']
        self.networks = {name: keras.models.load_model(path/(name.replace('-','_')+'.keras'), compile=False)
                         for name in self.names if name in ['GRU','LSTM'] or name.startswith('GRU-')}
        if self.scaler.n_features_in_ != len(self.features):
            raise ValueError('Scaler không khớp số lượng đặc trưng.')

    def _run(self, f, positions):
        # position is the target row; len(f) represents the unknown next session.
        r = f['r'].iloc[1:].to_numpy(dtype=float)
        if len(r) < 100 or not np.isfinite(r).all():
            raise ValueError('Cần đủ lịch sử lợi suất hợp lệ.')
        X = np.stack([f.iloc[i-self.lookback:i][self.features].to_numpy(dtype=np.float32) for i in positions])
        if X.shape[1:] != (self.lookback,len(self.features)) or not np.isfinite(X).all():
            raise ValueError('Cửa sổ đặc trưng không đủ hoặc chứa NaN/inf.')
        X = self.scaler.transform(X.reshape(-1,len(self.features))).reshape(X.shape).astype(np.float32)
        paths = econometric_paths(100*r,self.params,self.config['fiaparch_lag_count'])
        # returns start at row 1, hence position - 1.
        out = {m: np.maximum(v[np.asarray(positions)-1],self.minimum) for m,v in paths.items()}
        details = {}
        for name, net in self.networks.items():
            z = net.predict(X,verbose=0).ravel()
            if name.startswith('GRU-'):
                base = name[4:]; p = self.residual.loc[name]
                residual = z*p['Residual_Train_Std']+p['Residual_Train_Mean']
                lam = float(self.lambdas[name]); out[name] = np.maximum(out[base]+lam*residual,self.minimum)
                details[name] = (out[base],residual,lam)
            else:
                out[name] = np.maximum(z*self.config['target_numeric_scale'],self.minimum)
        frame = pd.DataFrame(out)[self.names]
        if not np.isfinite(frame.to_numpy()).all():
            raise ValueError('Dự báo không hữu hạn.')
        return frame, details

    def forecast(self, history):
        f = make_features(history,self.config['fiszeder_scale'])
        if f.index[-1] < pd.Timestamp(self.config['validation_end']):
            raise ValueError('Không dự báo trước thời điểm kết thúc Validation bằng bộ mô hình đã lưu.')
        predictions, details = self._run(f,[len(f)])
        table = pd.DataFrame({'Model':self.names,'Sigma':predictions.iloc[0].to_numpy()})
        for name,(base,residual,lam) in details.items():
            mask = table.Model==name
            table.loc[mask,'Baseline'] = float(base[0])
            table.loc[mask,'Residual'] = float(residual[0])
            table.loc[mask,'Lambda'] = lam
        return table, float(f.r.iloc[-60:].mean())

    def replay(self, history, dates):
        f = make_features(history,self.config['fiszeder_scale'])
        dates = pd.DatetimeIndex(dates)
        if (dates <= pd.Timestamp(self.config['validation_end'])).any():
            raise ValueError('Chỉ kiểm tra ngoài mẫu Test.')
        positions = f.index.get_indexer(dates)
        if (positions < self.lookback+50).any():
            raise ValueError('Ngày replay không có hoặc thiếu lịch sử.')
        out,_ = self._run(f,positions)
        out.index = dates
        return out


def calculate_var(sigma, mu, capital, confidence):
    if not 0 < confidence < 1 or capital < 0 or sigma <= 0:
        raise ValueError('Tham số VaR không hợp lệ.')
    q = mu + NormalDist().inv_cdf(1-confidence)*sigma
    return q, max(0.,capital*(-np.expm1(q)))
