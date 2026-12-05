"""
Keeps the transcription models loaded only while they are needed.

The models (Whisper, alignment, PyAnnote) occupy about 3 GB of GPU memory and 1.2 GB of
RAM on the RTX 5090 even when idle, next to the LLM on the same card. They are loaded on
first use and freed again after `idle_seconds` without a transcription; loading takes
about 7 s from the image. `idle_seconds <= 0` keeps them loaded for the lifetime of the
process (previous behaviour).
"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional

logger = logging.getLogger(__name__)


class ModelHolder:
    def __init__(
        self,
        loader: Callable[[], Any],
        unloader: Callable[[Any], None],
        idle_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._loader = loader
        self._unloader = unloader
        self.idle_seconds = idle_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._models: Any = None
        self._loaded = False
        self._users = 0
        self._last_used = clock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    @property
    def loaded(self) -> bool:
        return self._loaded

    def load(self) -> Any:
        """Loads the models if they are not loaded; counts as use for the idle timer."""
        with self._lock:
            return self._ensure_loaded()

    def _ensure_loaded(self) -> Any:
        if not self._loaded:
            started = self._clock()
            self._models = self._loader()
            self._loaded = True
            logger.info(f"Transcription models loaded in {self._clock() - started:.1f}s")
        self._last_used = self._clock()
        return self._models

    @contextmanager
    def use(self, on_load: Optional[Callable[[], None]] = None) -> Iterator[Any]:
        """The models for one transcription; they are not freed while in use."""
        with self._lock:
            if not self._loaded and on_load:
                on_load()
            models = self._ensure_loaded()
            self._users += 1
        try:
            yield models
        finally:
            with self._lock:
                self._users -= 1
                self._last_used = self._clock()

    def unload_if_idle(self) -> bool:
        with self._lock:
            if (
                not self._loaded
                or self._users
                or self.idle_seconds <= 0
                or self._clock() - self._last_used < self.idle_seconds
            ):
                return False
            self._unload()
            logger.info(f"Transcription models freed after {self.idle_seconds:.0f}s without use")
            return True

    def _unload(self) -> None:
        models, self._models, self._loaded = self._models, None, False
        self._unloader(models)

    def start(self) -> None:
        if self.idle_seconds <= 0 or self._thread:
            return
        interval = max(1.0, min(30.0, self.idle_seconds / 4))

        def loop() -> None:
            while not self._stop.wait(interval):
                try:
                    self.unload_if_idle()
                except Exception:  # noqa: BLE001
                    logger.exception("Freeing the transcription models failed")

        self._thread = threading.Thread(target=loop, name="model-idle", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            if self._loaded and not self._users:
                self._unload()
