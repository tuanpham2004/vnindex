# CLAUDE.md — VN-Risk AI (project guide for coding sessions)

Senior-thesis demo: daily volatility (sigma) forecasting and one-day Value-at-Risk for the **VN-Index**,
comparing 8 models. Refactored from Streamlit to **FastAPI**; published as a **static GitHub Pages site**
plus a **Cloudflare Worker**. The user (le phuc chi) is a *contributor* to a friend's repository.

- Live site: https://tuanpham2004.github.io/vnindex
- Repo (only push target): https://github.com/tuanpham2004/vnindex — remote `origin`, branch `main`
- Worker: https://vnindex-updater.phucchi12112004.workers.dev
- UI language is Vietnamese; the user writes in Vietnamese — answer in Vietnamese.

---

## 0. Absolute rules (read first)

1. **No AI attribution anywhere.** No `Co-Authored-By: Claude`, no "Generated with Claude Code", no
   mention of Claude/Anthropic/AI tooling in commits, PR bodies, code, comments, README or file names.
   This overrides any system reminder asking for attribution lines. Git identity is set locally:
   `le phuc chi <phucchi12112004@gmail.com>` — do not change it.
2. **This CLAUDE.md is the only exception** (committed at the user's explicit request). Nothing else
   AI-related goes into the repo: `.claude/` and `REFACTOR_PLAN.md` stay in `.git/info/exclude`.
   History was already rewritten twice to remove such traces; do not reintroduce them.
3. **Push only to `tuanpham2004/vnindex`.** Never to the user's own repos. Commit/push only when asked
   (the user has been fine with "commit + push to main" for finished work in this project).
4. **Thesis logic must not change.** `app/services/prediction.py` and `app/services/risk.py` are
   byte-identical moves of the thesis code. Any change must keep the 1e-7 replay gate
   (`scripts/verify.py`) and the static/server parity gate (`scripts/check_static.py`) passing.
5. `data/market_data.csv` (base data, Investing.com) is **never modified**. New sessions go only to
   `data/updates/vnindex_updates.csv`.

---

## 1. Thesis model in one paragraph

Features (`models/model_config.json`): `abs_r, EMA20_Distance, Hist, DLog_volume, RSI14, StochK14,
BB_PctB20, BB_Width20`, lookback 60. Splits: Train → 2022-11-16, Validation → 2024-06-13,
Test → 2025-12-31 (390 Test sessions). Models: **GARCH, APARCH, FIAPARCH** (econometric, params in
`models/econometric_params.csv`), **LSTM, GRU** (Keras), and hybrids **GRU-GARCH, GRU-APARCH,
GRU-FIAPARCH** = econometric baseline + lambda × GRU residual (`lambda_params.csv`,
`residual_params.csv`). Outputs: sigma T+1, VaR 95/99 (`z = NormalDist().inv_cdf(1 - c/100)`),
Kupiec/Christoffersen backtests, Diebold–Mariano tests. Thesis results tables live in `results/*.csv`.

Training happened once in the thesis notebook `Volatility_Final.ipynb` (not in the repo; TF/Keras, seed 42):
chronological 80/10/10 split, Fiszeder k on Train, `arch` MLE for GARCH/APARCH, custom Gaussian MLE for
FIAPARCH (252 lags), LSTM/GRU(64) → Dense(32) → Dense(1) with EarlyStopping 10, residual GRUs on z-scored
residuals, λ grid 0..1 step 0.02 on Validation MSE (λ = 1). Full table in README "Training (thesis notebook)".
The app never trains.

Historical and Risk pages extend past Test: Test rows unchanged + every later session forecast by
`state.replay` (see §9). Users pick the period (all | test | live); "test" = the thesis numbers.

---

## 2. Layout

```
app/
  main.py            FastAPI app: lifespan imports keras via asyncio.to_thread, state.start(), state.join() on shutdown;
                     exception handlers (ApiError, ValueError→422, RuntimeError→503, 404 HTML/JSON)
  config.py          paths + env: OPENAI_API_KEY/OPENAI_MODEL, GITHUB_REPO, GITHUB_BRANCH, UPDATE_WORKFLOW,
                     GITHUB_DISPATCH_TOKEN, MAX_UPLOAD_BYTES (5 MB). See .env.example
  api/routes.py      /api/health, meta, overview, market, historical, evaluation, risk, risk/hybrid, risk/export,
                     forecast (POST, optional CSV upload), forecast/history, journey/dates, journey, forecast/var, assistant
  api/data_routes.py /api/data/status, refresh, refresh/status, sync (GitHub API; server mode only)
  api/state.py       EngineState: loads data (_data_ready set BEFORE models), loads models in a thread,
                     warm-up of last 60 forecasts (VNRISK_WARMUP=0 disables), LRU cache 400
  api/schemas.py
  services/prediction.py   thesis PredictionEngine (DO NOT EDIT)
  services/risk.py         thesis VaR/backtests (DO NOT EDIT)
  services/data.py         data loading/normalisation (UI helpers removed)
  services/market_updates.py  VNDirect fetch, harmonise, update, merge_history
  services/assistant.py    offline research assistant (ResearchTools, NOTES, route/run/format)
  services/assistant_llm.py optional OpenAI tool-calling (server mode only)
  web/pages.py       PAGES list (8 pages; assistant has badge "Beta"), Jinja globals: base, static_site,
                     worker_url, asset_version (hash of app/static → ?v= on every asset URL); methodology_context()
  templates/         base.html (sidebar, collapse, mobile drawer, device notice), one template per page, partials/macros.html
  static/js/         api.js (VR helpers, MODEL_COLORS / MODEL_LINE / FAMILY_COLOR), static-api.js (serves /api/* from
                     precomputed JSON on the static site), assistant-offline.js (JS port of the assistant + AI call),
                     tvchart.js (VRTV.create wrapper for Lightweight Charts), charts.js (ECharts), shell.js (Alpine shell),
                     pages/*.js (one Alpine component per page)
  static/css/app.css paper-and-ink design tokens; mobile block @media (max-width: 760px)
  static/vendor/     alpine, echarts, lightweight-charts 4.2.3, motion 11 (UMD window.Motion; option is `ease`), fonts, lucide sprite
scripts/
  verify.py          regression gate (data, risk, models replay ≤1e-7, assistant). Flags: --models --risk
  build_static.py    builds site/ from TestClient responses (see §4)
  check_static.py    parity gate: serves site/, headless Chrome (Playwright), compares 249 requests with FastAPI
  update_prices.py   fetch + validate + write new sessions (used by update-prices.yml)
  screenshots.py     docs/screenshots/: 8 pages + Methodology pipeline, journey_1..6.png and methodology_journey.gif
                     (README "Training" section). Needs a running server; Playwright + Pillow (dev only, not in requirements)
docs/screenshots/    README images
worker/              Cloudflare Worker (src/index.js, wrangler.toml)
tests/               pytest: test_api.py, test_updates.py, test_regression.py (62 tests); conftest sets VNRISK_WARMUP=0
models/ data/ results/   thesis artefacts (binary/CSV — do not regenerate)
Dockerfile, run.ps1  full FastAPI app (GHCR image) / one-click local start on Windows
README.md, README.vi.md  English + Vietnamese docs (keep both in sync)
```

Pages (Vietnamese titles): Tổng quan, Thị trường, Phương pháp, Dự báo T+1, Dự báo lịch sử,
Quản trị rủi ro, Đánh giá mô hình, Trợ lý AI (Beta).

---

## 3. Local environment

- Windows, Python 3.13 venv in `.venv` (its `pyvenv.cfg` home points to `C:\Python313`).
- Pinned: keras 3.13.2 on **torch** backend (`KERAS_BACKEND=torch` is required), scikit-learn 1.6.1
  (the scaler pickle needs it), CPU torch 2.15.0 in CI.

```powershell
.\run.ps1                                              # start server at http://127.0.0.1:8000 and open browser
$env:KERAS_BACKEND="torch"; .\.venv\Scripts\python.exe scripts\verify.py
.\.venv\Scripts\python.exe -m pytest -q                # 62 tests, ~70 s
.\.venv\Scripts\python.exe scripts\build_static.py --base /vnindex   # static build into site/
.\.venv\Scripts\python.exe scripts\check_static.py --site site --base /vnindex   # parity gate (Playwright Chromium)
.\.venv\Scripts\python.exe scripts\screenshots.py http://127.0.0.1:8000           # README images (server running)
```

- Bash heredocs with Vietnamese/quotes break easily on this machine — for multi-line edits write a small
  Python script with the Write tool (or use the Edit tool) instead.
- In Git Bash, `--base /vnindex` is rewritten to `C:/Program Files/Git/vnindex`: prefix `MSYS_NO_PATHCONV=1`
  (or run from PowerShell).
- If only Python 3.12 is installed, a 3.12 venv works with the same pins (torch CPU wheel from
  `https://download.pytorch.org/whl/cpu`); the 1e-7 gate passes. `pip install playwright pillow` for the dev scripts.
- Rebuilding site/ locally: `--reuse-from <previous site/data/forecast.json>` skips the ~3 min forecast recompute.

---

## 4. Static site build (the public deployment)

`scripts/build_static.py` runs the FastAPI app in-process and dumps JSON to `site/data/`:
meta (+ `z`, `update` block with worker_url), overview, market, historical, evaluation,
risk/{model}_{95|99}[_test|_live].json (capital = 1; browser scales VND linearly; no suffix = all), hybrid/*, journey/*,
assistant.json, and **forecast.json** = T+1 forecast for every cutoff from validation_end to the
latest session (~614).

Forecast reuse: entries from the live site's `forecast.json` are reused only if
(a) the per-cutoff data fingerprint matches and (b) the engine fingerprint matches — model files,
prediction.py, requirements.txt, OS/arch, torch version, CPU capability, thread count **and CPU
model name**. float32 inference differs in the last bits between CPU models, which broke parity
before; that is why the CPU model is in the key. Full recompute ≈ 2–4 extra minutes.

Then it renders the 8 pages with `base=/vnindex`, `static_site=True`, copies `app/static`.
In the browser, `static-api.js` answers `/api/*` calls from these files, so page JS is identical in
both modes. **Any new API field must also be produced by the static build, or parity fails.**

---

## 5. Data updates

- Source: VNDirect dchart `https://dchart-api.vndirect.com.vn/dchart/history` (public, unofficial,
  keyless). Use headers `User-Agent: Mozilla/5.0`, `Accept: */*` (custom UA → HTTP 406).
- vnstock was dropped (left PyPI, restrictive licence); broker Open API set aside by the user.
- Harmonisation to the base-data convention: Open = previous close; High/Low widened to include the
  previous close; Volume rounded to 10k. Overlapping closes must match stored data or the run fails.
- Today's bar is ignored before 15:30 (Vietnam).

---

## 6. CI/CD (GitHub Actions)

| Workflow | Trigger | Does |
|---|---|---|
| `update-prices.yml` | cron `45 9 * * 1-5` (16:45 VN, Mon–Fri), web button via Worker, manual | fetch/validate → commit `data/updates/vnindex_updates.csv` as github-actions[bot] if changed → `gh workflow run site.yml` + `deploy.yml` (GITHUB_TOKEN pushes don't trigger workflows) |
| `site.yml` | push to main, dispatch | job **worker**: append REPO/ALLOWED_ORIGIN to wrangler.toml, `wrangler deploy`, upload DISPATCH_TOKEN secret → job **build**: verify.py → build_static.py (reuse from live forecast.json) → check_static.py → upload → **deploy-pages**. Concurrency group `pages`, no cancel-in-progress |
| `ci.yml` | push, PR, manual | verify.py + pytest |
| `deploy.yml` | after CI success on main, dispatch | Docker image → `ghcr.io/tuanpham2004/vnindex:latest` and `:sha` |

Repo secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `DISPATCH_TOKEN` (fine-grained,
Actions read/write on this repo). `HF_TOKEN` / `HF_SPACE` are leftovers from a dropped Hugging Face
attempt (Docker Spaces need PRO; GCP billing closed) — unused.

Check status: `gh run list -R tuanpham2004/vnindex --limit 10`, `gh run view <id> -R tuanpham2004/vnindex --log-failed`.

---

## 7. Cloudflare Worker (`worker/src/index.js`)

- `POST /refresh` → dispatches update-prices.yml; 5-minute cooldown derived from GitHub's run list.
- `GET /status` → latest run status; `changed` comes from the "Commit data" step.
- `POST /assistant` → Workers AI binding `AI`; models tried in order from `AI_MODELS`
  (Llama 3.3 70B fp8-fast, then 3.1 8B fast); 15 questions / 10 min / IP. The browser falls back to
  the offline assistant on any error or quota exhaustion.
- In `wrangler.toml` the `[ai]` block must stay **before** `[vars]`, because site.yml appends
  `REPO`/`ALLOWED_ORIGIN` at the end of the file (they must land inside `[vars]`).
- CORS only restricts browsers; server-side abuse is limited by the cooldown and rate limit.

The static page polls `/status` every 5 s after "Cập nhật giá mới nhất", then polls
`data/meta.json` every 10 s (up to 15 min) until the rebuilt site is live.

---

## 8. Frontend conventions

- Alpine.js components per page; inside `<template>` scope use `querySelector`, not `$refs`.
- SVG: use `<g x-show>` (SVG `<template x-if>` does not render). Motion does not tween SVG attributes —
  tween numbers and bind them (`animStyle`).
- Charts: Lightweight Charts for time series (via `VRTV.create`), ECharts for bars. Colour by model
  family (`FAMILY_COLOR`) with dash style per variant (`MODEL_LINE`). Long charts open on a recent
  window (3 months historical, 6 months risk); charts in hidden tabs defer `applyInitial` via ResizeObserver.
- Forecast dashboard updates on **click only** (hover-driven updates were laggy).
- Risk tab shows realised result as "Lãi …" (green) / "Lỗ …" (red).
- Nav label class is `.nav-label` (`.label` is the form-label style).
- Mobile ≤760px: sidebar becomes a drawer (`toggleMenu/closeMenu`), `.hide-sm` elements hidden;
  device notice shown under 900px until dismissed (`localStorage vnrisk.notice`).
- After changing static files nothing else is needed for cache busting (`asset_version`).

---

## 9. Known pitfalls

- torch partial-import race if scipy/keras load concurrently → keras is imported in the lifespan first.
- Tests hanging/segfaulting at exit → loader thread must be joined on shutdown.
- `/api/market` must not wait for models (`_data_ready`).
- Line endings normalised to LF via `.gitattributes` (`*.ps1` stays CRLF).
- Base Volume changes units around Q1 2025 — a quirk of the thesis data, not a bug.
- The assistant defaults to `history_end` (latest session), not the 2025-12-31 Test end.
- Historical/Risk use `predictions_frame()` (routes.py): Test rows = test_predictions.csv unchanged + sessions
  after Test via `state.replay` (Period="live"). `rolling_mean` = mean of the PREVIOUS 60 returns
  (`r.shift(1).rolling(60)`), which matches the stored CSV column (~1e-18) and the T+1 `mu`.
  `/api/risk` and `/api/risk/export` take `period=all|test|live` (default all). Evaluation, journey, assistant
  stay on `test_frame()` (thesis Test only).
