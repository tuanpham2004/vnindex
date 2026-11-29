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

## Deployment (GitHub Actions)

| Workflow | Trigger | What it does |
|---|---|---|
| `Update prices` (`.github/workflows/update-prices.yml`) | weekdays 16:45 VN, web button, manual | Fetches and validates new sessions, commits `data/updates/`, triggers `Deploy` |
| `CI` (`.github/workflows/ci.yml`) | push / pull request | Installs CPU torch and the requirements, runs `scripts/verify.py` (1e-7 gate) and `pytest` |
| `Deploy` (`.github/workflows/deploy.yml`) | after `CI` succeeds on `main`, or manually | Builds the Docker image and publishes `ghcr.io/<owner>/<repo>:latest`; then deploys to a Hugging Face Space if configured |

To enable the live demo on Hugging Face Spaces (free CPU tier, 16 GB RAM):

1. Create a Hugging Face account and an access token with **write** permission.
2. In the GitHub repository, open **Settings → Secrets and variables → Actions**:
   - add the secret `HF_TOKEN` = the token;
   - add the variable `HF_SPACE` = `<hf-username>/vnindex` (the Space is created automatically).
3. Re-run the `Deploy` workflow. The app will be available at `https://huggingface.co/spaces/<hf-username>/vnindex`.

Without these settings, only the Docker image is published.

### Latest prices (GitHub Actions as the update engine)

`Update prices` (`.github/workflows/update-prices.yml`) appends new sessions to `data/updates/vnindex_updates.csv`. It runs in three ways: on weekdays at 16:45 Vietnam time, from the **Cập nhật giá mới nhất** button on the *Dự báo T+1* page, or by hand from the Actions tab.

1. Fetch daily VNINDEX bars from VNDirect's public chart endpoint. No key is needed; the endpoint is unofficial.
2. Check that the overlapping closes match the data already stored. Stop if they don't.
3. Convert the bars to the base-data convention:
   - Open = previous close;
   - High/Low widened to include the previous close;
   - Volume rounded to 10,000.

   On the 2025 overlap this reproduces Close and Open exactly, and High/Low on 95–99 % of days. Replacing the last 150 base sessions with converted VNDirect bars moves the T+1 sigma of every model by less than 0.04 % (relative).
4. Validate with the thesis' own `normalize_market` / `append_new`, run a forecast sanity check, commit the file and redeploy.

`data/market_data.csv`, the models and `results/` are never modified, and nothing is retrained. The web app merges the updates at startup. The button triggers the workflow, follows its progress, and pulls the result via **Đồng bộ**, so new data is used before the redeploy finishes.

To enable the button on the deployed site, the repository owner creates a fine-grained personal access token:
- repository access: this repository only;
- permission: **Actions: Read and write**.

Add it as the GitHub secret `DISPATCH_TOKEN`. The `Deploy` workflow copies it into the Space as `GITHUB_DISPATCH_TOKEN`. For local use, put it in `.env`. Without a token, **Đồng bộ** still pulls what the scheduled workflow has committed.

To run the updater locally:

```powershell
.\.venv\Scripts\python.exe scripts\update_prices.py
``` To run the image yourself:

```powershell
docker run -p 7860:7860 ghcr.io/<owner>/<repo>:latest
```

Then open `http://localhost:7860`. The optional `OPENAI_API_KEY` can be passed with `-e OPENAI_API_KEY=...` (or as a Space secret); it is never baked into the image.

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
| Apache ECharts | 5.5.1 | Apache-2.0 |
| Alpine.js | 3.14.1 | MIT |
| Inter (variable, latin / latin-ext / vietnamese) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Lucide icons | 0.468.0 | ISC |

License texts are in `app/static/vendor/licenses/`.
