VN-Risk AI - Stage 4 (inference)

1. Extract the contents into F:\VN_Risk_AI, beside existing app.py. Keep data/, models/, results/ unchanged.
2. From PowerShell in F:\VN_Risk_AI, choose your existing working virtual environment (example .venv):
   .\.venv\Scripts\python.exe -m pip install -r requirements_stage4.txt
3. Verify before starting Streamlit:
   $env:KERAS_BACKEND = "torch"
   .\.venv\Scripts\python.exe verify_models.py
   Expected: PASS: 390 sessions, 8 models; two truncated-history checks.
4. Start your existing app:
   .\.venv\Scripts\python.exe -m streamlit run app.py
5. Select 05 T1 Forecast (Streamlit automatically discovers pages/).

Optional input: only new sessions after 2025-12-31, with columns Date,VN_Index,Open,High,Low,Volume. Excel sheet name Index. Use the same Volume units as original data. Do not omit trading sessions. No live API or trading calendar is included.

Validated against uploaded test_predictions.csv using Keras 3.13.2 + torch 2.10.0 CPU on Linux; all 3120 predictions matched within 1e-7 decimal sigma. Scaler was saved with sklearn 1.6.1; local validation used 1.8.0 with version warning. Streamlit UI and Windows installation were not executed in the validation environment.
GARCH/APARCH use fixed-parameter explicit recursion, initialized with a 50-observation mean shock rather than arch's initial backcast/bounds; Test outputs matched. FIAPARCH keeps 3991 lags. No models retrained. Data after 2025 must be supplied by user.
