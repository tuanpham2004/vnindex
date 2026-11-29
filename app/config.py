"""Project paths and runtime settings (read from environment / .env)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"

MARKET_CSV = DATA_DIR / "market_data.csv"
PREDICTIONS_CSV = RESULTS_DIR / "test_predictions.csv"

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # python-dotenv is optional at runtime
    pass

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

# Price updates through GitHub Actions (workflow .github/workflows/update-prices.yml).
GITHUB_REPO = os.getenv("GITHUB_REPO", "tuanpham2004/vnindex").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip() or "main"
UPDATE_WORKFLOW = os.getenv("UPDATE_WORKFLOW", "update-prices.yml").strip() or "update-prices.yml"
# Fine-grained token with "Actions: read and write" on GITHUB_REPO only. Server-side; never sent to the browser.
GITHUB_DISPATCH_TOKEN = os.getenv("GITHUB_DISPATCH_TOKEN", "").strip()
