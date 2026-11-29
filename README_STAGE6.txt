VN-Risk AI - Stage 6
Extract into project root (same level as app.py). No existing files overwritten.
PowerShell:
  $env:KERAS_BACKEND = "torch"
  .\.venv\Scripts\python.exe verify_assistant.py
  .\.venv\Scripts\python.exe -m streamlit run app.py
Select AI Assistant. Offline mode is rule-based and local retrieval, not an LLM. Optional AI mode:
  .\.venv\Scripts\python.exe -m pip install -r requirements_stage6.txt
  Enter API key and available model name in sidebar; consent to external processing.
API costs separate from ChatGPT subscription. Do not commit keys. Only project data and tool outputs are sent, not entire dataset or weights. Local notes are based on notebook cells, not the full thesis. DM export lacks Metric, so no metric attribution is made. Uploads and cutoff on this page are independent of T1 Forecast. Restart Streamlit after changing model artifacts.
