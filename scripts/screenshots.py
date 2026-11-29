"""Capture 1920x1080 (2x) screenshots of every page into docs/screenshots/.

Dev-only: requires `pip install playwright` and Microsoft Edge (or `playwright install chromium`).
Run with the server already started on http://127.0.0.1:8000.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
PAGES = ["/", "/market", "/methodology", "/forecast", "/historical", "/risk", "/evaluation", "/assistant"]
NAMES = ["overview", "market", "methodology", "forecast", "historical", "risk", "evaluation", "assistant"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    external = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: external.append(r.url) if not r.url.startswith(BASE) and not r.url.startswith("data:") else None)
        for _ in range(240):
            if page.request.get(BASE + "/api/health").json().get("ready"):
                break
            page.wait_for_timeout(500)
        for i, (path, name) in enumerate(zip(PAGES, NAMES), start=1):
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(1500)  # chart animations
            page.screenshot(path=str(OUT / f"{i:02d}_{name}.png"))
            print("saved", f"{i:02d}_{name}.png")
        browser.close()
    print("console errors:", errors or "none")
    print("external requests:", external or "none")
    return 1 if errors or external else 0


if __name__ == "__main__":
    sys.exit(main())
