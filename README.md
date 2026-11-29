# VN-Risk AI

Web demo for a Fintech graduation thesis: forecasting the **one-day-ahead volatility (sigma) of the VN-Index** with 8 models and using the forecast to compute **one-day Value at Risk (VaR)**. The app runs fully offline on a Windows laptop. The UI is in Vietnamese.

![Overview](docs/screenshots/01_overview.png)

## Features

- **Dự báo T+1**: runs the 8 saved models for the session after the last known date. You can append new OHLCV sessions (CSV/XLSX) and choose a historical cutoff. Includes a one-day VaR simulator in VND.
- **Quản trị rủi ro**: out-of-sample VaR 95%/99% on the Test set, with violations, Binomial/Kupiec/Christoffersen tests, a single-session simulator, CSV export and a hybrid decomposition (baseline → correction → hybrid).
- **Đánh giá mô hình**: MSE/MAE on Validation and Test, the saved VaR backtests, and one-sided Diebold–Mariano tests with Holm correction.
- **Trợ lý AI**: a Vietnamese research assistant. Offline mode is deterministic, needs no internet and is the default. The optional OpenAI mode uses tool calling over the same local results.
- **Thị trường**, **Dự báo lịch sử** and **Phương pháp** cover market data, Test-period forecasts against the target, and the methodology overview.

## Methodology (summary)

| Item | Value |
|---|---|
| Data | VN-Index daily OHLCV, 04/01/2010 – 31/12/2025 (3,992 sessions) |
| Target | `sigma_target = k · sigma_GK` (extended Garman–Klass, Fiszeder scale `k` fitted on Train). This is a proxy, not observed volatility |
| Inputs (deep models) | 60-session lookback × 8 features (`abs_r`, `EMA20_Distance`, `Hist`, `DLog_volume`, `RSI14`, `StochK14`, `BB_PctB20`, `BB_Width20`), scaler fitted on Train |
| Models | GARCH, APARCH, FIAPARCH · LSTM, GRU · GRU-GARCH, GRU-APARCH, GRU-FIAPARCH |
| Hybrid | `sigma = max(sigma_baseline + λ · GRU_residual, sigma_min)`, λ chosen on Validation (λ = 1 for all three) |
| VaR | `q = μ + Φ⁻¹(α) · σ̂`, where μ is the mean of the last 60 log-returns; `VaR = V · max(0, −(e^q − 1))` |
| Splits | Train ≤ 16/11/2022 · Validation ≤ 13/06/2024 · Test ≤ 31/12/2025 (390 sessions) |

See the **Phương pháp** page in the app for the full pipeline and formulas.

## Key results (Test, 390 sessions; read from `results/`)

| Model | MSE | MAE | VaR 99% hits (exp. 3.9) | VaR 95% hits (exp. 19.5) |
|---|---|---|---|---|
| GRU | 2.732e-05 | 0.00337 | 13 | 28 |
| LSTM | 2.815e-05 | 0.00341 | 13 | 28 |
| GRU-FIAPARCH | 2.928e-05 | 0.00361 | 13 | 27 |
| GRU-APARCH | 2.970e-05 | 0.00369 | 13 | 25 |
| GRU-GARCH | 3.063e-05 | 0.00373 | 14 | 26 |
| APARCH | 3.505e-05 | 0.00429 | 9 | 21 |
| GARCH | 3.827e-05 | 0.00448 | 9 | 20 |
| FIAPARCH | 4.083e-05 | 0.00517 | 6 | 16 |

- **Diebold–Mariano (Holm, 5%)**: each of the 3 hybrids beats its econometric baseline. GRU vs. each hybrid is not significant.
- **VaR 99%**: FIAPARCH is closest to the nominal 1% rate and is the only model whose Kupiec test does not reject H0. At 95%, Kupiec does not reject H0 for any model.

## Quick start (Windows PowerShell)

Requires Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.ps1
```

`run.ps1` starts the server on `http://127.0.0.1:8000` and opens the browser once it responds. The models load in the background; the top bar shows *Đang tải mô hình…* until they are ready.

You can also start the server manually:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keyboard shortcuts: `P` toggles presentation mode (larger text and charts); `1`–`8` jump between pages.

## Optional LLM mode

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`). The key stays on the server and is never sent to the browser. The AI mode is enabled only when a key is present, and the user must tick the consent box before anything is sent. API costs are billed separately by OpenAI.

## Uploading new sessions

- Columns: `Date, VN_Index, Open, High, Low, Volume`. For Excel, the data must be in sheet `Index`. Maximum file size is 5 MB.
- Only sessions **after 31/12/2025**, with no gaps and no duplicate dates.
- Volume must use the same units as the base data (plain numbers or `K`/`M`/`B` suffixes). High and Low must be consistent with Open and Close.
- The earliest allowed cutoff is the end of Validation (13/06/2024).

## Project structure

```
app/
  main.py            FastAPI app, startup, error handlers
  config.py          paths and .env settings
  services/          thesis logic (prediction, risk, assistant, data); no web code
  api/               JSON endpoints (/api/...), schemas, shared engine state
  web/pages.py       HTML routes
  templates/         Jinja2 pages (base + 8 pages)
  static/            CSS, JS, vendored libraries, fonts and icons
data/                market_data.csv (read-only); updates/ new sessions appended by the updater
models/              saved models, scaler and parameters (read-only, never retrained)
results/             saved thesis results (read-only)
scripts/verify.py    numerical regression and data checks
scripts/screenshots.py  page screenshots (dev-only, needs Playwright)
tests/               pytest: regression gate and API tests
```

API documentation is available at `/api/docs` while the server is running.

## Verification

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
.\.venv\Scripts\python.exe -m pytest -q
```

`verify.py` replays the whole Test period through the inference engine. It must match `results/test_predictions.csv` for all 8 models within `1e-7`, and it recomputes the VaR backtests against `results/var_backtest.csv`. Flags `--models --risk --assistant --data` run single checks.

## Deployment: public website (GitHub Pages + GitHub Actions)

The public site **https://tuanpham2004.github.io/vnindex** is fully static, so no server or paid hosting is needed. GitHub Actions does all the computing and Pages serves the result.

```
16:45 Mon–Fri, or the "Cập nhật giá mới nhất" button (via Cloudflare Worker)
   → Update prices   fetch new sessions, validate, commit data/updates/
   → Site            run the thesis code on all data, precompute every result as JSON,
                     render the 8 pages, check them against the server app, publish to Pages
```

| Workflow | Trigger | What it does |
|---|---|---|
| `Update prices` (`update-prices.yml`) | weekdays 16:45 VN, the web button, manual | Fetches and validates new sessions, commits `data/updates/`, triggers `Site` |
| `Site` (`site.yml`) | push to `main`, after `Update prices`, manual | Deploys the Worker, builds the static site (`scripts/build_static.py`), runs the parity gate (`scripts/check_static.py`), publishes to Pages |
| `CI` (`ci.yml`) | push / pull request | `scripts/verify.py` (1e-7 gate) and `pytest` |
| `Deploy` (`deploy.yml`) | after `CI` on `main`, manual | Publishes the Docker image of the full app to `ghcr.io/<owner>/<repo>` |

What the static site keeps and drops:

- **Same numbers as the server app.** `build_static.py` saves the FastAPI responses themselves. `check_static.py` opens the built site in a browser and compares 188 requests (forecasts at many cutoffs, risk for all models and confidence levels at several capitals, hybrid, historical windows, VaR, assistant answers) with the server. The publish stops on any difference.
- **T+1 forecasts are precomputed for every cutoff** from the end of Validation to the latest session. Unchanged cutoffs are reused between builds, keyed by a fingerprint of the data and the model files, so a daily update only computes the new days.
- **Kept:** the offline assistant, ported line by line to JavaScript (`assistant-offline.js`).
- **Not available on the static site:** CSV upload and the OpenAI mode. Both remain in the full app (`run.ps1` or the Docker image).

### One-time setup (repository owner)

1. **Settings → Pages → Source: GitHub Actions.**
2. Secrets (**Settings → Secrets and variables → Actions → Secrets**):
   - `DISPATCH_TOKEN`: a fine-grained GitHub token. Repository access: this repository only. Permission: **Actions: Read and write**.
   - `CLOUDFLARE_API_TOKEN`: a Cloudflare API token made from the *Edit Cloudflare Workers* template.
   - `CLOUDFLARE_ACCOUNT_ID`: your Cloudflare account ID.

   A free Cloudflare account works; no card is needed. Pick a `workers.dev` subdomain once in the dashboard.
3. Run the `Site` workflow.

The Cloudflare Worker (`worker/`) holds `DISPATCH_TOKEN`, because a static page cannot keep a secret. It exposes `POST /refresh` (starts `Update prices`, at most once every 5 minutes) and `GET /status`. To use a Worker URL other than the one the deploy reports, set the repository variable `WORKER_URL`.

### Price source

`Update prices` fetches daily VNINDEX bars from VNDirect's public chart endpoint. No key is needed; the endpoint is unofficial. The workflow then:

1. Checks that the overlapping closes match the data already stored, and stops if they don't.
2. Converts the bars to the base-data convention:
   - Open = previous close;
   - High/Low widened to include the previous close;
   - Volume rounded to 10,000.

   On the 2025 overlap this reproduces Close and Open exactly, and High/Low on 95–99 % of days. Replacing the last 150 base sessions with converted VNDirect bars moves the T+1 sigma of every model by less than 0.04 % (relative).
3. Validates with the thesis' own `normalize_market` / `append_new`, runs a forecast sanity check, and commits.

`data/market_data.csv`, the models and `results/` are never modified, and nothing is retrained.

To update and build locally:

```powershell
.\.venv\Scripts\python.exe scripts\update_prices.py
.\.venv\Scripts\python.exe scripts\build_static.py --out site
```

## Limitations & disclaimer

- `sigma_target` is a range-based proxy, not directly observed volatility.
- VaR assumes conditionally normal returns for a position that tracks the VN-Index. It is **not** the maximum loss.
- The system forecasts the size of moves, not their direction. It gives no buy/sell signals.
- Historical Test results do not guarantee future performance. "Không bác bỏ H0" does not prove H0.
- There is no live market data; the base data ends on 31/12/2025.
- This is a research prototype, not investment advice.

## Third-party assets (vendored in `app/static/vendor/`)

| Asset | Version | License |
|---|---|---|
| TradingView Lightweight Charts™ | 4.2.3 | Apache-2.0 (attribution shown on charts and in the footer) |
| Motion | 11.11.17 | MIT |
| Apache ECharts | 5.5.1 | Apache-2.0 |
| Alpine.js | 3.14.1 | MIT |
| Inter (variable, latin / latin-ext / vietnamese) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Lucide icons | 0.468.0 | ISC |
| Source Serif 4 (variable) | Fontsource 5.1.0 | SIL OFL 1.1 |

License texts are in `app/static/vendor/licenses/`.
