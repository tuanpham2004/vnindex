# VN-Risk AI

### Live demo: **https://tuanpham2004.github.io/vnindex**

Fintech graduation thesis demo: forecasting the **one-day-ahead volatility (sigma) of the VN-Index** with 8 models and turning the forecast into a **one-day Value at Risk (VaR)**. Every number on the site comes from the saved thesis models and results. Nothing is retrained.

The UI is in Vietnamese. Data: research set 04/01/2010 – 31/12/2025, plus new sessions appended automatically every trading day.

![Forecast T+1 dashboard](docs/screenshots/04_forecast.png)

---

## Contents

1. [What the site does](#what-the-site-does)
2. [Methodology](#methodology)
3. [Key results](#key-results)
4. [Architecture](#architecture)
5. [Data refresh (reload) cycle](#data-refresh-reload-cycle)
6. [CI/CD](#cicd)
7. [MLOps: how the thesis numbers stay correct](#mlops-how-the-thesis-numbers-stay-correct)
8. [AI assistant (Beta)](#ai-assistant-beta)
9. [Run locally](#run-locally)
10. [Repository setup (owner, one time)](#repository-setup-owner-one-time)
11. [Project structure](#project-structure)
12. [Limitations and disclaimer](#limitations-and-disclaimer)
13. [Third-party assets](#third-party-assets)

---

## What the site does

| Page | Content |
|---|---|
| **Tổng quan** | Headline KPIs, VN-Index over the last 12 months, key thesis results |
| **Thị trường** | VN-Index price, volume, log-returns and the volatility proxy. Four charts with synced crosshair and time range |
| **Phương pháp** | Animated pipeline. **"Hành trình của một phiên"** plays one real Test session end to end: candle → Garman–Klass target → 60×8 feature window → models → comparison with the actual value → VaR and violation. The training step is labelled as a schematic |
| **Dự báo T+1** | Linked dashboard for the next session: 8-model comparison, forecasts at the last 60 cutoffs, hybrid decomposition, VaR simulator and detail table. Selecting a model highlights it in every panel; clicking a date shows the whole page at that cutoff; any panel can be expanded |
| **Dự báo lịch sử** | Test-period forecasts against `Sigma_Target`, with windowed MSE/MAE. Opens on the last 3 months; zoom out for the full period |
| **Quản trị rủi ro** | VaR 95%/99% with violations, Binomial/Kupiec/Christoffersen tests, a single-session simulator, CSV export and the hybrid breakdown |
| **Đánh giá mô hình** | MSE/MAE (Validation, Test), saved VaR backtests, one-sided Diebold–Mariano tests with Holm correction |
| **Trợ lý AI** `BETA` | Vietnamese Q&A. Offline mode is deterministic; the Beta AI mode explains the same numbers in natural language ([details](#ai-assistant-beta)) |

Time-series charts behave like TradingView:
- scroll to zoom, drag to pan, drag the price axis to stretch it, double-click to reset;
- range buttons (1T / 3T / 6T / 1N / Tất cả), and a legend that follows the cursor;
- hover a legend item to highlight that series, click it to hide or show it;
- PNG export.

Colours encode the model family (econometric = steel blue, deep learning = green, hybrid = clay). Within a family, models are told apart by line style.

## Methodology

| Item | Value |
|---|---|
| Data | VN-Index daily OHLCV, 04/01/2010 – 31/12/2025 (3,992 sessions), plus new sessions (see [refresh](#data-refresh-reload-cycle)) |
| Target | `sigma_target = k · sigma_GK`: extended Garman–Klass, with the Fiszeder scale `k` fitted on Train. A proxy, not observed volatility |
| Inputs (deep models) | 60-session lookback × 8 features (`abs_r`, `EMA20_Distance`, `Hist`, `DLog_volume`, `RSI14`, `StochK14`, `BB_PctB20`, `BB_Width20`), StandardScaler fitted on Train |
| Models | GARCH, APARCH, FIAPARCH · LSTM, GRU · GRU-GARCH, GRU-APARCH, GRU-FIAPARCH |
| Hybrid | `sigma = max(sigma_baseline + λ · GRU_residual, sigma_min)`, λ chosen on Validation (λ = 1 for all three) |
| VaR | `q = μ + Φ⁻¹(α) · σ̂` (μ = mean of the last 60 log-returns); `VaR = V · max(0, −(e^q − 1))` |
| Splits | Train ≤ 16/11/2022 · Validation ≤ 13/06/2024 · Test ≤ 31/12/2025 (390 sessions) |

## Key results

Test set, 390 sessions; read from `results/`.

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

## Architecture

```
                         ┌──────────────────────── GitHub repository ─────────────────────────┐
                         │ data/ models/ results/ (frozen thesis artifacts) · app/ · scripts/ │
                         └───────────────┬───────────────────────────────┬────────────────────┘
                                         │ GitHub Actions                │
   16:45 Mon–Fri ──► Update prices ──────┤ (fetch · validate · commit)   │ push to main
   web button ─┐                         ▼                               ▼
               │                     Site workflow: run the thesis code ─► precompute JSON ─► parity gate ─► GitHub Pages
               │                                                                                │
   Browser ◄───┴──── Cloudflare Worker (holds the GitHub token; Workers AI for the Beta assistant) ◄┘ static site
```

- **Public site:** static files on GitHub Pages. No server runs while people browse. All results are computed beforehand in GitHub Actions by the same Python code as the full app (`app/services/`), then saved as JSON. The browser only filters them, scales VND amounts by capital and applies the VaR formula.
- **Full app (local / Docker):** FastAPI + the same templates, plus CSV upload and the OpenAI mode. `scripts/build_static.py` renders the static site by calling this app's API, so both versions share one codebase.
- **Cloudflare Worker** (`worker/`, free plan): the static site's only "backend". It does two things:
  - relays the "Cập nhật giá mới nhất" button to GitHub (keeping the token secret, max once per 5 minutes);
  - answers Beta AI questions with Workers AI.

## Data refresh (reload) cycle

| When | What happens | Visible on the site |
|---|---|---|
| **16:45 Mon–Fri** (Vietnam time, scheduled) | `Update prices` fetches daily VNINDEX bars from VNDirect's public chart endpoint and checks that overlapping closes match the stored data. It converts the bars to the base-data convention, validates them with the thesis' own `normalize_market` / `append_new`, runs a forecast sanity check, and commits `data/updates/vnindex_updates.csv` | ~5–8 min later |
| **"Cập nhật giá mới nhất"** button (page *Dự báo T+1*) | Same workflow, started on demand through the Worker. The page shows progress and reloads its data when the new build is live. If there is no new session, it says so | ~1 min (no new data) / ~5–8 min (new data) |
| Weekends and holidays | The workflow finds no new session and changes nothing | — |
| Before 15:30 | Today's bar is ignored, because the session is not final | — |

Notes:
- `data/market_data.csv` is never modified. New sessions live only in `data/updates/` and are appended at load time.
- VNDirect bars are converted to the research data's convention:
  - Open = previous close;
  - High/Low widened to include the previous close;
  - Volume rounded to 10,000.

  On the 2025 overlap this reproduces Close and Open exactly, and High/Low on 95–99 % of days. Swapping in converted VNDirect bars moves the T+1 sigma by < 0.04 % (relative).
- If the source changes or disagrees with stored data, the workflow fails and the site keeps the last good data.
- Scheduled runs may start 5–15 minutes late at busy times. Scheduled workflows are paused by GitHub after 60 days without repository activity; the daily data commits prevent that.

## CI/CD

| Workflow | Trigger | Steps | Blocks on failure |
|---|---|---|---|
| `CI` (`ci.yml`) | every push and pull request | Install pinned deps (CPU torch) → `scripts/verify.py` → `pytest` (61 tests) | — (reports) |
| `Update prices` (`update-prices.yml`) | 16:45 Mon–Fri, web button, manual | Fetch → validate → forecast sanity check → commit data → trigger `Site` and `Deploy` | commit if any check fails |
| `Site` (`site.yml`) | push to `main`, after `Update prices`, manual | 1. Deploy the Worker (wrangler) → 2. `verify.py --models --risk` → 3. `build_static.py` → 4. `check_static.py` parity gate → 5. publish to Pages | publishing if the regression gate or the parity gate fails (the previous version stays online) |
| `Deploy` (`deploy.yml`) | after `CI` on `main`, manual | Build and push the Docker image of the full app to `ghcr.io/tuanpham2004/vnindex` | — |

Data commits are made by `github-actions[bot]`.

## MLOps: how the thesis numbers stay correct

The models are **frozen artifacts**: `models/` holds the 5 Keras networks, the scaler and the parameter CSVs; `results/` holds the thesis outputs. The app only runs inference. These guards keep the numbers identical everywhere:

1. **Numerical regression gate** (`scripts/verify.py`, in CI and before every site build):
   - replays all 390 Test sessions through the inference engine, which must match `results/test_predictions.csv` within **1e-7** for all 8 models;
   - recomputes the VaR backtests, which must match `results/var_backtest.csv`;
   - checks the data contract and runs the reference assistant questions.
2. **Pinned environment:** `requirements.txt` pins numpy, pandas, scipy, scikit-learn 1.6.1, keras 3.13.2 and torch 2.15.0 (the versions the artifacts were saved with).
3. **Parity gate** (`scripts/check_static.py`): opens the built static site in a real browser and compares **198 requests** with the FastAPI app. These cover forecasts at many cutoffs, risk for every model × confidence at several capitals, hybrid, historical windows, VaR, the session journeys and the assistant's answers. The page is not published if anything differs.
4. **Data validation before use:**
   - new sessions must overlap the stored data exactly;
   - they must pass the thesis' own validation;
   - the 8 models must still produce finite forecasts.
5. **Reproducible precomputation:** T+1 forecasts for every cutoff are cached between builds. They are reused only when a fingerprint matches; the fingerprint covers the data up to that cutoff, the model files, the inference code, the pinned requirements, and the **CPU instruction set / torch build**. Float32 network inference can differ in the last bits between CPU types, so results from another machine type are recomputed instead of reused.
6. **No training in production:** retraining is out of scope. A new model would come from the research notebook and replace the frozen artifacts in a reviewed commit, where every gate above would run again.

## AI assistant (Beta)

| Mode | How it works | Cost / limits |
|---|---|---|
| **Nội bộ** (default) | Deterministic. Routes the question to a fixed "tool" (scores, backtest, DM, λ, forecast, VaR, method notes) and prints the real numbers with their source. The same logic runs in Python (full app) and in JavaScript (static site); the parity gate checks they match | Free, offline |
| **AI `BETA`** (static site) | The browser builds a compact **context** from the real results: T+1 forecasts and VaR for the chosen settings, scores, backtests, DM, λ and relevant method notes. It sends the question and context to the Worker, which asks **Cloudflare Workers AI** (Llama 3.3 70B, falling back to Llama 3.1 8B). The model is instructed to use only numbers from the context and to name the section it used. The context is shown under each answer | Cloudflare free allocation (10,000 neurons/day); max 15 questions per 10 min per visitor |
| **AI (OpenAI)** (full app only) | Tool calling over the same local results; needs `OPENAI_API_KEY` in `.env` | Paid by the key owner |

If the AI is unavailable (quota used up, rate limit, network), the site answers with the offline mode and says so. Users must tick a consent box before questions are sent to an AI service.

## Run locally

Requires Windows PowerShell and Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.ps1
```

This opens `http://127.0.0.1:8000`. The full app adds CSV/XLSX upload of new sessions and the OpenAI mode (copy `.env.example` to `.env`). Models load in the background, and the recent T+1 forecasts are pre-computed right after.

Other commands:

```powershell
.\.venv\Scripts\python.exe scripts\verify.py                 # regression gate
.\.venv\Scripts\python.exe -m pytest -q                      # tests
.\.venv\Scripts\python.exe scripts\update_prices.py          # fetch new sessions now
.\.venv\Scripts\python.exe scripts\build_static.py --out site # build the static site
.\.venv\Scripts\python.exe scripts\check_static.py --site site # parity gate (needs Playwright + Edge/Chrome)
docker run -p 7860:7860 ghcr.io/tuanpham2004/vnindex:latest   # full app from the published image
```

## Repository setup (owner, one time)

1. **Settings → Pages → Source: GitHub Actions.**
2. **Settings → Secrets and variables → Actions → Secrets:**

| Secret | What it is |
|---|---|
| `DISPATCH_TOKEN` | Fine-grained GitHub token. Repository access: this repository only. Permission: **Actions: Read and write**. Lets the Worker start `Update prices` |
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token made from the *Edit Cloudflare Workers* template |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare account ID |

Optional: set the repository variable `WORKER_URL` to override the Worker URL that the deploy reports.

The free Cloudflare plan needs no card. Pick a `workers.dev` subdomain once in the dashboard. Workers AI is used through the Worker's `AI` binding, so no extra key is needed.

## Project structure

```
app/
  main.py                 FastAPI app (startup, error handlers)
  config.py               paths and .env settings
  services/               thesis logic: prediction, risk, assistant, data, market_updates (no web code)
  api/                    JSON API (/api/...), data/update routes, engine state and caches
  web/pages.py            HTML routes (also used by the static build)
  templates/              Jinja2 pages
  static/                 CSS, JS (charts, static data layer, offline assistant), vendored libraries
data/market_data.csv      research data (read-only)
data/updates/             sessions appended by Update prices
models/  results/         frozen thesis artifacts (read-only)
scripts/                  verify, update_prices, build_static, check_static, screenshots
tests/                    pytest: regression gate, API, updater
worker/                   Cloudflare Worker (update relay + Workers AI assistant)
.github/workflows/        CI, Update prices, Site, Deploy
Dockerfile                image of the full app
```

## Limitations and disclaimer

- `sigma_target` is a range-based proxy, not directly observed volatility.
- VaR assumes conditionally normal returns for a position that tracks the VN-Index. It is **not** the maximum loss.
- The system forecasts the size of moves, not their direction, and gives no buy/sell signals.
- New sessions come from an unofficial public source and are converted to the research convention (see above).
- The AI assistant is a **Beta** feature: answers can be imprecise, so always check them against the pages with the numbers.
- Historical Test results do not guarantee future performance. "Không bác bỏ H0" does not prove H0.
- Research prototype, not investment advice.

## Third-party assets

Vendored in `app/static/vendor/`; license texts are in `app/static/vendor/licenses/`.

| Asset | Version | License |
|---|---|---|
| TradingView Lightweight Charts™ | 4.2.3 | Apache-2.0 (attribution shown on charts and in the footer) |
| Motion | 11.11.17 | MIT |
| Apache ECharts | 5.5.1 | Apache-2.0 |
| Alpine.js | 3.14.1 | MIT |
| Inter (variable) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Source Serif 4 (variable) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Lucide icons | 0.468.0 | ISC |
