"""Capture README screenshots into docs/screenshots/.

- 01..08: every page at 1920x1080.
- methodology_pipeline.png, journey_1..6.png: the Methodology page's pipeline and each stage of
  "Hành trình của một phiên" after its animation has finished.
- methodology_journey.gif: the whole journey playing at 1x (needs Pillow; skipped without it).

Dev-only: requires `pip install playwright pillow` and Microsoft Edge (or `playwright install chromium`).
Run with the server already started on http://127.0.0.1:8000 (or pass another base URL, e.g. a served site/).
"""
import io
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
PAGES = ["/", "/market", "/methodology", "/forecast", "/historical", "/risk", "/evaluation", "/assistant"]
NAMES = ["overview", "market", "methodology", "forecast", "historical", "risk", "evaluation", "assistant"]
GIF_WIDTH = 960


def wait_ready(page):
    for _ in range(240):
        try:
            if page.request.get(BASE + "/api/health").json().get("ready"):
                return
        except Exception:
            return  # static site: no /api/health
        page.wait_for_timeout(500)


def capture_pages(browser, errors, external):
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(BASE) and not r.url.startswith("data:") else None)
    page.add_init_script("localStorage.setItem('vnrisk.notice','1')")
    wait_ready(page)
    for i, (path, name) in enumerate(zip(PAGES, NAMES), start=1):
        page.goto(BASE + path, wait_until="networkidle")
        page.wait_for_timeout(2500)  # chart animations
        page.screenshot(path=str(OUT / f"{i:02d}_{name}.png"))
        print("saved", f"{i:02d}_{name}.png")
    page.close()


def capture_journey(browser, errors):
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1.5)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.add_init_script("localStorage.setItem('vnrisk.notice','1')")
    page.goto(BASE + "/methodology", wait_until="networkidle")
    page.wait_for_timeout(2000)
    page.locator(".card").filter(has=page.locator(".pipe")).first.screenshot(path=str(OUT / "methodology_pipeline.png"))
    card = page.locator(".card.jr")
    card.scroll_into_view_if_needed()
    ticks = page.locator(".jr-tick")
    for i in range(ticks.count()):
        ticks.nth(i).click()
        page.wait_for_timeout(6000)  # longest stage is 5 s at 1x
        card.screenshot(path=str(OUT / f"journey_{i + 1}.png"))
        print("saved", f"journey_{i + 1}.png")
    try:
        from PIL import Image
    except ImportError:
        print("Pillow not installed: methodology_journey.gif skipped")
        page.close()
        return
    page.set_viewport_size({"width": 1280, "height": 1000})
    page.locator(".jr-controls button", has_text="Từ đầu").click()
    frames = []
    for _ in range(124):  # ~30 s of playback
        frames.append(Image.open(io.BytesIO(card.screenshot(scale="css"))).convert("RGB"))
        page.wait_for_timeout(150)
    page.close()
    small = [f.resize((GIF_WIDTH, round(f.height * GIF_WIDTH / f.width)), Image.LANCZOS) for f in frames]
    palette = small[len(small) // 2].quantize(colors=128, method=Image.MEDIANCUT)
    quantized = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in small]
    quantized[0].save(OUT / "methodology_journey.gif", save_all=True, append_images=quantized[1:], duration=250, loop=0, optimize=True)
    print("saved methodology_journey.gif", len(frames), "frames")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    errors, external = [], []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            browser = p.chromium.launch()
        capture_pages(browser, errors, external)
        capture_journey(browser, errors)
        browser.close()
    print("console errors:", errors or "none")
    print("external requests:", external or "none")
    return 1 if errors or external else 0


if __name__ == "__main__":
    sys.exit(main())
