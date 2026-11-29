VN-Risk AI - Stage 5
Extract into the existing project root (same directory as app.py).
Keep all Stage 4 source and Lambda=1 artifacts unchanged.
PowerShell:
  .\.venv\Scripts\python.exe -m pip install -r requirements_stage5.txt
  .\.venv\Scripts\python.exe verify_risk.py
  $env:KERAS_BACKEND = "torch"
  .\.venv\Scripts\python.exe -m streamlit run app.py
Select Risk Management in the automatic Streamlit sidebar.
The new page uses saved out-of-sample Test forecasts; T1 Forecast remains the live-inference page.
Date filtering affects the plot only, not the full-Test hypothesis tests.
