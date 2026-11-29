# VN-Risk AI - one-click start on Windows.
# Usage (PowerShell, from the project folder):  .\run.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Virtual environment not found. Create it first:" -ForegroundColor Yellow
    Write-Host "  py -3.13 -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

$env:KERAS_BACKEND = "torch"
$url = "http://127.0.0.1:8000"

# Open the browser as soon as the server answers.
$null = Start-Job -ArgumentList $url -ScriptBlock {
    param($u)
    for ($i = 0; $i -lt 120; $i++) {
        try {
            Invoke-WebRequest -Uri "$u/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
            Start-Process $u
            return
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
}

Write-Host "Starting VN-Risk AI at $url (Ctrl+C to stop)..." -ForegroundColor Cyan
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
