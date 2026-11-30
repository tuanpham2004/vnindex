"""Shared runtime state: the inference engine (loaded once, in the background) and a forecast cache."""
import hashlib
import os
import threading
from collections import OrderedDict

import pandas as pd

from app.config import MARKET_CSV, MODEL_DIR


class EngineState:
    """Loads `PredictionEngine` once in a background thread so the web server starts immediately."""

    def __init__(self):
        self._ready = threading.Event()
        self._data_ready = threading.Event()  # base + update history (set before models load)
        self._engine = None
        self._history = None
        self._base = None
        self.updates_error = None
        self.error = None
        self._predict_lock = threading.Lock()
        self._cache = OrderedDict()
        self._cache_lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()
        self._warm = None

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._load, name="engine-loader", daemon=True)
            self._thread.start()

    def _load(self):
        try:
            from app.services.prediction import PredictionEngine, normalize_market

            self._base = normalize_market(pd.read_csv(MARKET_CSV))
            self._history = self._merge_updates()
            self._data_ready.set()
            self._engine = PredictionEngine(MODEL_DIR)
            if os.getenv("VNRISK_WARMUP", "1") != "0":
                self._warm = threading.Thread(target=self._warmup, name="forecast-warmup", daemon=True)
                self._warm.start()
        except Exception as exc:  # surfaced through /api/health
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            self._data_ready.set()
            self._ready.set()

    def recent_cutoffs(self, history, n):
        """The last n sessions of `history` that are valid forecast cutoffs (end of Validation or later)."""
        from app.api.routes import model_config

        floor = pd.Timestamp(model_config()["validation_end"])
        return [d for d in history.index if d >= floor][-n:]

    def _warmup(self, n=60):
        """Pre-compute the recent T+1 forecasts used by the Forecast page (newest first)."""
        try:
            history = self._history
            for day in reversed(self.recent_cutoffs(history, n)):
                if self._stop.is_set():
                    return
                self.forecast(history.loc[:day])
        except Exception:
            pass  # warm-up is an optimisation only

    def join(self, timeout=180):
        """Stop background work and wait; called on shutdown so torch is never torn down mid-call."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
        if self._warm is not None:
            self._warm.join(timeout)

    @property
    def ready(self):
        return self._ready.is_set() and self.error is None

    @property
    def loading(self):
        return not self._ready.is_set()

    def wait(self, timeout=180):
        self.start()
        if not self._ready.wait(timeout):
            raise RuntimeError("Mô hình đang được tải, vui lòng thử lại sau ít giây.")
        if self.error:
            raise RuntimeError("Không tải được mô hình. Kiểm tra thư mục models/ và môi trường Python.")

    def wait_data(self, timeout=180):
        """Wait only for the market history (not the neural networks)."""
        self.start()
        if not self._data_ready.wait(timeout):
            raise RuntimeError("Dữ liệu đang được tải, vui lòng thử lại sau ít giây.")
        if self._history is None:
            raise RuntimeError("Không tải được dữ liệu thị trường.")

    @property
    def engine(self):
        self.wait()
        return self._engine

    @property
    def history(self):
        self.wait_data()
        return self._history

    def _merge_updates(self):
        """Base history plus data/updates (ignored, with a reason, if the file is invalid)."""
        from app.services.market_updates import merge_history, read_updates

        try:
            merged = merge_history(self._base, read_updates())
            self.updates_error = None
            return merged
        except Exception as exc:
            self.updates_error = f"Bỏ qua file cập nhật: {exc}"
            return self._base

    @property
    def base_history(self):
        self.wait_data()
        return self._base

    def reload_updates(self):
        """Re-read data/updates after it changed; clears cached forecasts."""
        self.wait_data()
        self._history = self._merge_updates()
        with self._cache_lock:
            self._cache.clear()
        return self._history

    def forecast(self, history):
        """Run (or reuse) the T+1 forecast for `history`; returns (table, mu, cutoff_str)."""
        digest = hashlib.sha256(pd.util.hash_pandas_object(history, index=True).values.tobytes()).hexdigest()
        key = (digest, str(history.index[-1].date()))
        with self._cache_lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        engine = self.engine
        with self._predict_lock:
            table, mu = engine.forecast(history)
        result = (table, mu, str(history.index[-1].date()))
        with self._cache_lock:
            self._cache[key] = result
            while len(self._cache) > 400:
                self._cache.popitem(last=False)
        return result

    def replay(self, history, dates):
        """One-step-ahead sigma for each session in `dates` (thesis `PredictionEngine.replay`, causal)."""
        engine = self.engine
        with self._predict_lock:
            return engine.replay(history, dates)


state = EngineState()
