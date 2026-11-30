# VN-Risk AI

**English** · [Tiếng Việt](README.vi.md)

### Live demo: **https://tuanpham2004.github.io/vnindex**

Fintech graduation thesis demo: forecasting the **one-day-ahead volatility (sigma) of the VN-Index** with 8 models and turning the forecast into a **one-day Value at Risk (VaR)**. Every number on the site comes from the saved thesis models and results. Nothing is retrained.

The UI is in Vietnamese. Data: research set 04/01/2010 – 31/12/2025, plus new sessions appended automatically every trading day.

![Forecast T+1 dashboard](docs/screenshots/04_forecast.png)

---

## Contents

1. [What the site does](#what-the-site-does)
   - [Historical and Risk pages: Test and after Test](#historical-and-risk-pages-test-and-after-test)
   - [Screenshots](#screenshots)
2. [Methodology](#methodology)
3. [Training (thesis notebook)](#training-thesis-notebook)
4. [Key results](#key-results)
5. [Architecture](#architecture)
6. [Data refresh (reload) cycle](#data-refresh-reload-cycle)
7. [Pipelines and schedulers](#pipelines-and-schedulers)
8. [MLOps: how the thesis numbers stay correct](#mlops-how-the-thesis-numbers-stay-correct)
9. [AI assistant (Beta)](#ai-assistant-beta)
10. [Run locally](#run-locally)
11. [Repository setup (owner, one time)](#repository-setup-owner-one-time)
12. [Project structure](#project-structure)
13. [Limitations and disclaimer](#limitations-and-disclaimer)
14. [Third-party assets](#third-party-assets)

---

## What the site does

| Page | Content |
|---|---|
| **Tổng quan** | Headline KPIs, VN-Index over the last 12 months, key thesis results |
| **Thị trường** | VN-Index price, volume, log-returns and the volatility proxy. Four charts with synced crosshair and time range |
| **Phương pháp** | Animated pipeline. **"Hành trình của một phiên"** plays one real Test session end to end: candle → Garman–Klass target → 60×8 feature window → models → comparison with the actual value → VaR and violation. The training step is labelled as a schematic ([how training was done](#training-thesis-notebook)) |
| **Dự báo T+1** | Linked dashboard for the next session: 8-model comparison, forecasts at the last 60 cutoffs, hybrid decomposition, VaR simulator and detail table. Selecting a model highlights it in every panel; clicking a date shows the whole page at that cutoff; any panel can be expanded |
| **Dự báo lịch sử** | One-step-ahead forecasts against `Sigma_Target` from the start of Test to the latest session (thesis Test set plus the sessions after it), with windowed MSE/MAE and presets All / Test / After Test. Opens on the last 3 months |
| **Quản trị rủi ro** | VaR 95%/99% with violations, Binomial/Kupiec/Christoffersen tests, a single-session simulator, CSV export and the hybrid breakdown. Backtest period: All (default), Test (the thesis results) or After Test |
| **Đánh giá mô hình** | MSE/MAE (Validation, Test), saved VaR backtests, one-sided Diebold–Mariano tests with Holm correction |
| **Trợ lý AI** `BETA` | Vietnamese Q&A. Offline mode is deterministic; the Beta AI mode explains the same numbers in natural language ([details](#ai-assistant-beta)) |

Time-series charts behave like TradingView:
- scroll to zoom, drag to pan, drag the price axis to stretch it, double-click to reset;
- range buttons (1T / 3T / 6T / 1N / Tất cả), and a legend that follows the cursor;
- hover a legend item to highlight that series, click it to hide or show it;
- PNG export.

Colours encode the model family (econometric = steel blue, deep learning = green, hybrid = clay). Within a family, models are told apart by line style.

### Historical and Risk pages: Test and after Test

The core idea: **the T+1 model produces sigma, and sigma goes into the VaR formula to give the threshold.** The Historical and Risk pages apply this to every past session from the start of Test up to the latest session, so each point is a genuine out-of-sample forecast. It is made with information up to the previous session, then compared with what actually happened.

| Period | Sessions | Where the numbers come from |
|---|---|---|
| **Test** (thesis) | 14/06/2024 – 31/12/2025, 390 sessions | `results/test_predictions.csv`, unchanged. These are the thesis results |
| **After Test** | 05/01/2026 – latest session (grows every trading day) | Computed at build time for each session in `data/updates/`:<ul><li>sigma from the saved models (`PredictionEngine.replay`, no retraining);</li><li>`Actual_Return` = log-return of the session;</li><li>`Sigma_Target` = k · sigma_GK;</li><li>`rolling_mean` (μ) = mean of the previous 60 returns.</li></ul>These are built exactly like the stored Test rows. μ is also the same μ the T+1 page uses |

How to use them:
- **Dự báo lịch sử**:
  - The **Cửa sổ** buttons pick the window: *Toàn bộ* (start of Test → latest), *Tập Test*, *Sau Test*, *6 tháng cuối*, *3 tháng cuối*. You can also type your own dates.
  - The MSE/MAE table is computed on the selected window.
  - The "Sau Test" arrow on the chart marks the first session after Test.
- **Quản trị rủi ro**:
  - **Giai đoạn backtest** picks the period: *Toàn bộ* (default), *Tập Test* or *Sau Test*. *Tập Test* reproduces the thesis results; cite these.
  - Hits, the Kupiec / Christoffersen tests, the 8-model comparison and the CSV export all follow the chosen period.
  - The Hybrid tab accepts any session.
  - Click a date on the VaR chart to see that session's simulated profit/loss.
  - Zooming only changes the view, not the tests.
- **Unchanged pages:** *Đánh giá mô hình*, the session journey on *Phương pháp* and the assistant stay on the thesis Test set.
- **Next session:** the VaR for the next, not yet traded session is on **Dự báo T+1**.

API: `GET /api/historical` returns `test_start`, `test_end`, `live_start`, `data_end`, `test_sessions`, `live_sessions`. `GET /api/risk` and `GET /api/risk/export` take `period=all|test|live` (default `all`).

### Screenshots

<details>
<summary>All 8 pages (click to expand)</summary>

| | |
|---|---|
| ![Tổng quan](docs/screenshots/01_overview.png) | ![Thị trường](docs/screenshots/02_market.png) |
| ![Phương pháp](docs/screenshots/03_methodology.png) | ![Dự báo T+1](docs/screenshots/04_forecast.png) |
| ![Dự báo lịch sử](docs/screenshots/05_historical.png) | ![Quản trị rủi ro](docs/screenshots/06_risk.png) |
| ![Đánh giá mô hình](docs/screenshots/07_evaluation.png) | ![Trợ lý AI](docs/screenshots/08_assistant.png) |

</details>

Regenerate with `scripts/screenshots.py` (see [Run locally](#run-locally)).

## Methodology

| Item | Value |
|---|---|
| Data | VN-Index daily OHLCV, 04/01/2010 – 31/12/2025 (3,992 sessions), plus new sessions (see [refresh](#data-refresh-reload-cycle)) |
| Target | `sigma_target = k · sigma_GK`: extended Garman–Klass, with the Fiszeder scale `k` fitted on Train. A proxy, not observed volatility |
| Inputs (deep models) | 60-session lookback × 8 features (`abs_r`, `EMA20_Distance`, `Hist`, `DLog_volume`, `RSI14`, `StochK14`, `BB_PctB20`, `BB_Width20`), StandardScaler fitted on Train |
| Models | GARCH, APARCH, FIAPARCH · LSTM, GRU · GRU-GARCH, GRU-APARCH, GRU-FIAPARCH |
| Hybrid | `sigma = max(sigma_baseline + λ · GRU_residual, sigma_min)`, λ chosen on Validation (λ = 1 for all three) |
| VaR | `q = μ + Φ⁻¹(α) · σ̂` (μ = mean of the last 60 log-returns); `VaR = V · max(0, −(e^q − 1))` |
| Splits | Train 25/05/2010 – 16/11/2022 (3,119) · Validation – 13/06/2024 (390) · Test – 31/12/2025 (390). Chronological, no shuffling |

## Training (thesis notebook)

![Hành trình của một phiên: the Methodology page animation](docs/screenshots/methodology_journey.gif)

*The "Hành trình của một phiên" player on the Methodology page, shown for session 31/12/2025: session data → feature window → training (schematic) → inference by 8 models → comparison with the actual value → VaR.*

Training was done **once**, in the research notebook `Volatility_Final.ipynb` (TensorFlow/Keras, seed 42). The notebook is not part of this repository, and training never runs in the app. The site only loads the saved outputs in `models/`. Keras 3 on the torch backend reproduces the 390 Test forecasts within 1e-7 (see [MLOps](#mlops-how-the-thesis-numbers-stay-correct)).

| # | Step | Details |
|---|---|---|
| 1 | Samples | Each sample is the 60 sessions **before** the target session × 8 features, with features shifted one session. The label is that session's `sigma_target`. Sessions without a full window (indicator warm-up) are dropped |
| 2 | Split | Chronological 80 % / 10 % / 10 %, no shuffling: Train 3,119 (25/05/2010 – 16/11/2022), Validation 390 (17/11/2022 – 13/06/2024), Test 390 (14/06/2024 – 31/12/2025) |
| 3 | Target scale | Fiszeder `k = √mean(r²) / √mean(sigma_GK²)` on Train = **1.119741**, so `sigma_target = k · sigma_GK` |
| 4 | GARCH(1,1), APARCH(1,1,1) | `arch` package: constant mean, normal errors, MLE on Train returns (in %), up to 600 iterations, and the fit must converge. The fitted parameters are then fixed and run over the whole series to produce one-step-ahead sigma |
| 5 | FIAPARCH(1,d,1) | Own Gaussian MLE of (ω, β, φ, d, γ, δ) with 252 lags in estimation and 2 starting points (both converge to the same loss). Bounds: d ∈ [0.05, 0.90], δ ∈ [0.8, 3], γ ∈ [−0.8, 0.8]. Deployment keeps the saved finite lag count (3,991) |
| 6 | Scaling | `StandardScaler` fitted on the Train feature windows. Deep-model targets are divided by the Train mean sigma (0.010036) |
| 7 | LSTM, GRU | Architecture: `Input(60, 8) → LSTM/GRU(64, dropout 0.2) → Dense(32, ReLU) → Dropout(0.2) → Dense(1)`. Training: Adam (lr 1e-3), MSE loss, batch 32, up to 50 epochs, no shuffling, EarlyStopping (val_loss, patience 10, best weights restored), ReduceLROnPlateau (×0.5, patience 3, min 1e-5). Best epoch: LSTM 28, GRU 19 |
| 8 | Hybrid residual GRUs | Residual = `sigma_target − sigma_baseline` (GARCH, APARCH or FIAPARCH), z-scored with the Train mean and std. The same GRU architecture is trained on it with EarlyStopping (patience 10); best epoch is 3 for all three |
| 9 | λ (Validation) | Grid 0 → 1, step 0.02 (51 values). For each hybrid, pick the λ that minimises the Validation MSE of `max(sigma_baseline + λ · residual, sigma_min)`. Result: **λ = 1** for all three. Validation MSE is 1.46–1.49e-05 vs. 1.87–3.06e-05 for the baseline alone |
| 10 | Test | Everything above is frozen. MSE/MAE, VaR backtests and DM tests are computed once on the 390 Test sessions ([Key results](#key-results)) |

Saved artifacts used by the app:

| File | Step |
|---|---|
| `models/model_config.json` | features, lookback, `k`, target scale, `min_sigma`, split dates, FIAPARCH lag count (2–6) |
| `models/econometric_params.csv` | GARCH / APARCH / FIAPARCH parameters (4–5) |
| `models/feature_scaler.pkl` | StandardScaler (6) |
| `models/LSTM.keras`, `models/GRU.keras` | deep models (7) |
| `models/GRU_GARCH.keras`, `GRU_APARCH.keras`, `GRU_FIAPARCH.keras`, `models/residual_params.csv` | residual GRUs and their Train mean/std (8) |
| `models/lambda_params.csv` | λ and the Validation MSE (9) |
| `results/*.csv` | Test predictions, scores, VaR backtests, DM tests (10) |

<details>
<summary>The 6 stages of the animation, one by one</summary>

| | |
|---|---|
| ![1 · Dữ liệu phiên](docs/screenshots/journey_1.png) | ![2 · Cửa sổ đặc trưng](docs/screenshots/journey_2.png) |
| ![3 · Huấn luyện (minh hoạ)](docs/screenshots/journey_3.png) | ![4 · Suy luận 8 mô hình](docs/screenshots/journey_4.png) |
| ![5 · So với thực tế](docs/screenshots/journey_5.png) | ![6 · VaR và backtest](docs/screenshots/journey_6.png) |

1. **Dữ liệu phiên**: OHLC candle and previous close → Garman–Klass variance → `sigma_target`.
2. **Cửa sổ đặc trưng**: the 60 × 8 window, coloured by its deviation from the Train mean.
3. **Huấn luyện (minh hoạ)**: Train → Validation (λ) → Test, with the saved λ.
4. **Suy luận 8 mô hình**: the three families, with hybrid = baseline + λ × residual.
5. **So với thực tế**: the 8 forecasts next to the actual `sigma_target`.
6. **VaR và backtest**: VaR 95 % / 99 % thresholds and whether the session was a violation.

![Pipeline on the Methodology page](docs/screenshots/methodology_pipeline.png)

</details>

## Key results

Thesis Test set, 390 sessions; read from `results/`. On the Risk page, choose **Tập Test** to see exactly these numbers. *Toàn bộ* and *Sau Test* add the sessions after Test ([details](#historical-and-risk-pages-test-and-after-test)).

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

## Pipelines and schedulers

Four GitHub Actions workflows run everything. No server or cron machine is needed; the only always-on component is the Cloudflare Worker, which only relays requests.

### Overview

```mermaid
flowchart LR
  S([Schedule<br/>16:45 Mon–Fri]) --> U
  B([Web button<br/>via Worker]) --> U
  M([Manual run]) --> U
  U[Update prices] -- new sessions --> C1[(commit<br/>data/updates)]
  C1 --> SITE
  C1 --> DEP
  P([Push to main]) --> CI[CI]
  P --> SITE[Site]
  CI -- success --> DEP[Deploy]
  SITE --> PAGES[(GitHub Pages)]
  SITE --> WK[(Cloudflare Worker)]
  DEP --> GHCR[(GHCR image)]
```

### Schedules and triggers at a glance

| Workflow | Scheduled | Other triggers | Concurrency | Timeout |
|---|---|---|---|---|
| **Update prices** (`update-prices.yml`) | `cron: "45 9 * * 1-5"` = **16:45 Vietnam time (UTC+7), Monday–Friday** | Web button (through the Worker), Actions tab, `gh workflow run` | group `update-prices`, a running job is never cancelled; only the newest waiting run is kept | 20 min |
| **Site** (`site.yml`) | — | push to `main`; dispatched by *Update prices* when data changed; manual | group `pages`, a running job is never cancelled; only the newest waiting run is kept | 40 min (build job) |
| **CI** (`ci.yml`) | — | push to `main`, pull requests, manual | — | 30 min |
| **Deploy** (`deploy.yml`) | — | after *CI* succeeds on `main`; dispatched by *Update prices*; manual | — | default |

Notes on the scheduler:
- GitHub cron is in UTC. `45 9` UTC is 16:45 in Vietnam, after the 15:00 close, so the day's bar is final.
- Scheduled runs can start 5–15 minutes late when GitHub is busy.
- GitHub pauses scheduled workflows after 60 days without repository activity. The daily data commits keep it active; if it is ever paused, re-enable it from the Actions tab.
- Commits pushed with the built-in `GITHUB_TOKEN` do not start other workflows. That is why *Update prices* starts *Site* and *Deploy* explicitly with `gh workflow run`.

### Pipeline 1: Update prices (data ingestion)

| Step | What it does | Fails / stops when |
|---|---|---|
| 1. Checkout, set up Python 3.13 | pip cache keyed on `requirements.txt` | — |
| 2. Install dependencies | CPU build of torch 2.15.0, then `requirements.txt` | install error |
| 3. Fetch and validate (`scripts/update_prices.py`) | Fetches daily VNINDEX bars from VNDirect, from 14 days before the last stored session up to today. Drops today's bar before 15:30. Then it:<ul><li>checks that the overlapping closes match the stored data;</li><li>converts new bars to the base-data convention;</li><li>validates with `normalize_market` / `append_new`;</li><li>runs the 8 models once as a forecast sanity check.</li></ul>It writes `changed`, `added` and `end` as step outputs | source unreachable or rejected; closes disagree; a bar is invalid; a forecast is not finite. Nothing is written |
| 4. Commit data | Commits `data/updates/vnindex_updates.csv` as `github-actions[bot]` | only runs when `changed == true` |
| 5. Rebuild website | `gh workflow run site.yml` and `gh workflow run deploy.yml` | only runs when `changed == true` |
| 6. Summary | Writes the number of new sessions and the new end date to the run summary | — |

Permissions: `contents: write` (commit), `actions: write` (start other workflows). Uses only the built-in token.

### Pipeline 2: Site (build, verify, publish)

| Job / step | What it does | Fails / stops when |
|---|---|---|
| **worker** · Deploy update relay | Writes `REPO` and `ALLOWED_ORIGIN` into `worker/wrangler.toml`, deploys with wrangler, and uploads `DISPATCH_TOKEN` as a Worker secret. Outputs the Worker URL (or the `WORKER_URL` variable) | wrangler error (skipped if `CLOUDFLARE_API_TOKEN` is missing) |
| **build** · Regression gate | `scripts/verify.py --models --risk`: replays the 390 Test sessions (≤ 1e-7) and recomputes the VaR backtests | any mismatch |
| **build** · Build site | `scripts/build_static.py`. Starts the FastAPI app in-process and saves its API responses as JSON: meta, overview, market, historical, evaluation, risk (8 models × 2 levels × period all/test/live), hybrid, assistant data, session journeys, and T+1 for every cutoff. Cutoff forecasts are reused from the live site's `forecast.json` when the fingerprint matches, so only new days are computed. It then renders the 8 pages with `base=/vnindex` and copies the static assets | any API error |
| **build** · Parity gate | `scripts/check_static.py`: serves the built site, opens it in headless Chrome and compares 249 requests with the FastAPI app | any difference |
| **build** · Upload artifact | `actions/upload-pages-artifact` | — |
| **deploy** · Publish | `actions/deploy-pages` to the `github-pages` environment | Pages not enabled |

If any step fails, nothing is published and the previous version of the site stays online.

Permissions: `contents: read`, `pages: write`, `id-token: write`. Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `DISPATCH_TOKEN`.

Typical duration: about 3 minutes when forecasts are reused, about 5–6 minutes when all 614 cutoffs are recomputed (new runner CPU type or a model/code change).

### Pipeline 3: CI (tests)

Installs the pinned environment (CPU torch), then runs `scripts/verify.py` (all checks) and `pytest` (62 tests: regression gate, every API endpoint including the Test / after-Test periods, the updater, data refresh, journeys). It reports only: it does not block publishing by itself. The same regression gate also runs inside *Site*.

### Pipeline 4: Deploy (Docker image)

Builds the Dockerfile (full FastAPI app with CPU torch) using the GitHub Actions cache, and pushes `ghcr.io/tuanpham2004/vnindex:latest` and `:<commit sha>`. It runs only after a successful *CI* on `main`, when dispatched by *Update prices*, or by hand.

### Runtime "schedulers" inside the apps

| Where | What | Why |
|---|---|---|
| FastAPI app, at startup | Loads models in a background thread, then **pre-computes the last 60 T+1 forecasts** (newest first). Disable with `VNRISK_WARMUP=0` | The *Dự báo T+1* page is instant on first open |
| FastAPI app, at shutdown | Stops the warm-up and waits for the loader thread | Avoids torch being torn down mid-call |
| Cloudflare Worker | Starts *Update prices* at most once per 5 minutes (it checks recent runs on GitHub, so it needs no extra storage) | Prevents button spam |
| Cloudflare Worker | Beta AI: 15 questions per 10 minutes per visitor; the Workers AI free allocation resets at 00:00 UTC | Keeps the free quota available |
| Browser (static site) | After "Cập nhật giá mới nhất", polls the run status every 5 s; when data changed, polls `data/meta.json` every 10 s until the rebuilt site is live (up to 15 min) | The page refreshes itself without a manual reload |

### Run or inspect a pipeline manually

From the repository's **Actions** tab: pick the workflow, then click **Run workflow** (branch `main`).

With the GitHub CLI:

```powershell
gh workflow run update-prices.yml -R tuanpham2004/vnindex     # fetch new sessions now
gh workflow run site.yml -R tuanpham2004/vnindex              # rebuild and republish the site
gh run list -R tuanpham2004/vnindex --limit 10                # recent runs and their status
gh run watch <run-id> -R tuanpham2004/vnindex                 # follow one run
gh run view <run-id> -R tuanpham2004/vnindex --log-failed     # logs of failed steps
```

Each *Update prices* run writes its result (new sessions, data end date) to the run summary. Each *Site* run logs how many cutoffs were reused and the parity result (`PASS: static site matches the server on N requests`).

## MLOps: how the thesis numbers stay correct

The models are **frozen artifacts**: `models/` holds the 5 Keras networks, the scaler and the parameter CSVs; `results/` holds the thesis outputs. The app only runs inference. These guards keep the numbers identical everywhere:

1. **Numerical regression gate** (`scripts/verify.py`, in CI and before every site build):
   - replays all 390 Test sessions through the inference engine, which must match `results/test_predictions.csv` within **1e-7** for all 8 models;
   - recomputes the VaR backtests, which must match `results/var_backtest.csv`;
   - checks the data contract and runs the reference assistant questions.
2. **Pinned environment:** `requirements.txt` pins numpy, pandas, scipy, scikit-learn 1.6.1, keras 3.13.2 and torch 2.15.0 (the versions the artifacts were saved with).
3. **Parity gate** (`scripts/check_static.py`): opens the built static site in a real browser and compares **249 requests** with the FastAPI app. These cover forecasts at many cutoffs, risk for every model × confidence at several capitals, hybrid, historical windows, VaR, the session journeys and the assistant's answers. The page is not published if anything differs.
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
.\.venv\Scripts\python.exe scripts\screenshots.py           # README images; server must be running (Playwright, Pillow for the GIF)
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
docs/screenshots/         README images: 8 pages, Methodology animation (GIF + 6 stages)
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
- Sessions after Test are forecast with models frozen at the end of 2025. Their accuracy can drift as the market changes, and nothing is retrained automatically.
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
