VN-Risk AI | Stage 7
1. Stop Streamlit. Back up app.py, pages and .streamlit/config.toml (if present).
2. Extract this ZIP directly into the existing project root. Replace app.py and the 3 existing pages; do not overwrite data/models/results or the existing prediction/risk/assistant modules. The archive does not include them.
3. In PowerShell, use your existing venv:
   .\.venv\Scripts\python.exe -m pip show streamlit
   If version is below 1.36: .\.venv\Scripts\python.exe -m pip install -r requirements_stage7.txt
4. .\.venv\Scripts\python.exe verify_ui_data.py
5. $env:KERAS_BACKEND = "torch"
   .\.venv\Scripts\python.exe -m streamlit run app.py
6. Open localhost:8501. Test all seven navigation entries. Use offline assistant unless you want API.
Theme is configured by .streamlit/config.toml (hidden directory on some systems). Start from project root. No model retraining or new dependencies beyond Streamlit minimum version. Existing T+1, risk and assistant page calculations are unchanged. UI data verification only checks saved artifacts, not browser rendering; verify_models.py, verify_risk.py and verify_assistant.py remain available.
