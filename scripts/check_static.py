"""Parity gate: the static site must return the same results as the server app.

Serves the built site locally, opens it in a real browser (Playwright: Edge/Chrome/Chromium),
runs the same /api requests through the static data layer, and compares them with the
FastAPI app (TestClient). Exit code 1 on any mismatch.

Usage: python scripts/check_static.py [--site site] [--base /vnindex]
"""
import argparse
import functools
import http.server
import json
import math
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KERAS_BACKEND", "torch")

SITE_DIR = None
MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]
QUESTIONS = [
    "Mô hình nào có MSE tốt nhất trên Test?", "MAE trên Validation xếp hạng thế nào?",
    "Volatility T+1 của GRU-FIAPARCH là bao nhiêu?", "Dự báo T+1 của các mô hình",
    "VaR 99% của GRU-FIAPARCH với vốn 500 triệu là bao nhiêu?", "VaR 95% của GARCH với vốn 2 tỷ là bao nhiêu?",
    "Tính VaR phiên tiếp theo", "So sánh backtesting VaR 99% của FIAPARCH và GRU", "Kupiec của LSTM thế nào?",
    "Residual và Lambda trong Hybrid có ý nghĩa gì?", "Hiệu chỉnh residual T+1 bao nhiêu?",
    "Kết quả kiểm định Diebold-Mariano và Holm?", "Lambda bằng bao nhiêu?", "Biến mục tiêu Garman Klass là gì?",
    "Nên mua VN-Index hôm nay không?", "Dự báo ngày 12/01/2026", "VaR với vốn 300 vnd là bao nhiêu", "xin chào",
    "GRU - APARCH so với APARCH có tốt hơn không, kiểm định DM?", "Overfitting và hạn chế của mô hình?",
]


def close(a, b, path, errors):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in b:
            if k not in a:
                errors.append(f"{path}.{k}: missing in static")
            else:
                close(a[k], b[k], f"{path}.{k}", errors)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            errors.append(f"{path}: length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            close(x, y, f"{path}[{i}]", errors)
    elif isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str) or isinstance(b, str):
        if a != b:
            errors.append(f"{path}: {a!r} != {b!r}")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
            errors.append(f"{path}: {a!r} != {b!r}")
    elif a != b:
        errors.append(f"{path}: {a!r} != {b!r}")


def serve(site, base):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path):
            if base and path.startswith(base):
                path = path[len(base):] or "/"
            return super().translate_path(path)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def cases(meta, forecast_dates, test_dates):
    reqs = [("GET", "/api/overview", None), ("GET", "/api/evaluation", None)]
    reqs += [("GET", f"/api/market?range={r}", None) for r in ("1y", "3y", "all")]
    reqs += [("GET", "/api/historical", None),
             ("GET", "/api/historical?models=GRU,GARCH&start=2025-01-01&end=2025-03-31", None),
             ("GET", "/api/historical?models=LSTM&start=2024-12-15", None),
             ("GET", f"/api/historical?start={meta['splits']['test_start']}&end={meta['splits']['test_end']}", None),
             ("GET", "/api/historical?models=GRU-FIAPARCH,FIAPARCH&start=2025-12-01", None)]
    for m in MODELS:
        for c in (95, 99):
            for cap in (0, 123456789, 100000000):
                reqs.append(("GET", f"/api/risk?model={m}&confidence={c}&capital={cap}", None))
            for period in ("all", "test", "live"):
                reqs.append(("GET", f"/api/risk?model={m}&confidence={c}&capital=250000000&period={period}", None))
    reqs.append(("GET", "/api/risk?period=xyz", None))
    for h in ("GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"):
        for d in ("", test_dates[0], test_dates[len(test_dates) // 2], test_dates[-1]):
            reqs.append(("GET", f"/api/risk/hybrid?hybrid={h}" + (f"&date={d}" if d else ""), None))
    step = max(1, len(forecast_dates) // 12)
    cutoffs = [None, "2024-06-13", "2025-06-01"] + forecast_dates[::step] + [forecast_dates[-1]]
    reqs += [("FORM", "/api/forecast", c) for c in cutoffs]
    journeys = json.loads((Path(SITE_DIR) / "data" / "journey" / "index.json").read_text(encoding="utf-8"))["dates"]
    reqs += [("GET", "/api/journey/dates", None)] + [("GET", f"/api/journey?date={j['date']}", None) for j in journeys]
    reqs += [("GET", "/api/forecast/history?n=60", None), ("GET", "/api/forecast/history?n=20&cutoff=2025-06-01", None),
             ("GET", f"/api/forecast/history?n=5&cutoff={forecast_dates[len(forecast_dates) // 2]}", None)]
    for sigma, mu, cap, conf in [(0.0115, 0.0008, 5e8, 99), (0.009954, -0.0003, 1e8, 95), (0.02, 0.0, 0, 99)]:
        reqs.append(("POST", "/api/forecast/var", {"sigma": sigma, "mu": mu, "capital": cap, "confidence": conf}))
    settings = [{}, {"model": "GRU", "confidence": 95, "capital": 250000000}, {"split": "Validation", "metric": "MAE"},
                {"cutoff": "2025-06-01"}, {"cutoff": forecast_dates[len(forecast_dates) // 2], "model": "GRU-GARCH"}]
    for q in QUESTIONS:
        for s in settings:
            reqs.append(("ASSIST", "/api/assistant", dict(s, question=q)))
    return reqs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default=str(ROOT / "site"))
    parser.add_argument("--base", default="")
    args = parser.parse_args()
    site, base = Path(args.site), args.base.rstrip("/")
    global SITE_DIR
    SITE_DIR = site
    meta = json.loads((site / "data" / "meta.json").read_text(encoding="utf-8"))
    forecast_dates = json.loads((site / "data" / "forecast.json").read_text(encoding="utf-8"))["dates"]
    test_dates = [r["Date"] for r in json.loads((site / "data" / "historical.json").read_text(encoding="utf-8"))["rows"]]

    from fastapi.testclient import TestClient
    from playwright.sync_api import sync_playwright

    from app.main import app

    server = serve(site, base)
    url = f"http://127.0.0.1:{server.server_address[1]}{base}/"
    errors, checked = [], 0
    with TestClient(app) as client, sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome", None):
            try:
                browser = p.chromium.launch(channel=channel) if channel else p.chromium.launch()
                break
            except Exception:
                continue
        if browser is None:
            raise SystemExit("No browser available for the parity check.")
        page = browser.new_page()
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("() => window.VRStatic && window.VRAssistant")
        for kind, path, payload in cases(meta, forecast_dates, test_dates):
            if kind == "GET":
                expected = client.get(path)
                js = f"VRStatic.handle({json.dumps(path)}, {{}})"
            elif kind == "FORM":
                expected = client.post(path, data={"cutoff": payload} if payload else {})
                js = (f"(() => {{ const f = new FormData(); {('f.append(\"cutoff\", ' + json.dumps(payload) + ');') if payload else ''}"
                      f" return VRStatic.handle({json.dumps(path)}, {{ method: 'POST', body: f }}); }})()")
            else:
                expected = client.post(path, json=payload)
                js = f"VRStatic.handle({json.dumps(path)}, {{ method: 'POST', body: {json.dumps(json.dumps(payload))} }})"
            actual = page.evaluate(f"async () => {{ try {{ return {{ ok: true, body: await {js} }}; }} catch (e) {{ return {{ ok: false, error: e.message }}; }} }}")
            label = f"{kind} {path} {json.dumps(payload, ensure_ascii=False) if payload else ''}"
            if expected.status_code != 200:
                if actual["ok"] or actual["error"] != expected.json().get("error"):
                    errors.append(f"{label}: expected error {expected.json()} got {actual}")
            elif not actual["ok"]:
                errors.append(f"{label}: static error {actual['error']}")
            else:
                want = expected.json()
                if kind == "ASSIST":
                    want = {k: want[k] for k in ("answer", "sources", "understood", "cutoff")}
                close(actual["body"], want, label, errors)
            checked += 1
        browser.close()
    server.shutdown()
    if errors:
        print(f"PARITY FAILED: {len(errors)} difference(s) in {checked} requests")
        for e in errors[:40]:
            print("  -", e[:300])
        sys.exit(1)
    print(f"PASS: static site matches the server on {checked} requests.")


if __name__ == "__main__":
    main()
