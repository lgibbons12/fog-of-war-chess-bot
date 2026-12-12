"""Low-overhead stack sampler for diagnosing slow moves (stderr diagnostics only).

A daemon thread samples one target thread's Python stack every ``interval``
seconds while active. ``report`` returns the functions seen most often (by
innermost frames and by any frame), so a 20 s move can be attributed without
cProfile's overhead. Never affects move choice.
"""
from __future__ import annotations

from collections import Counter
import sys
import threading


class StackSampler:
    def __init__(self, interval: float = 0.05):
        self.interval = interval
        self.inner: Counter = Counter()
        self.any: Counter = Counter()
        self.samples = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._target = 0

    def start(self) -> None:
        self.inner.clear(); self.any.clear(); self.samples = 0
        self._target = threading.get_ident()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(1.0)

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            frame = sys._current_frames().get(self._target)
            if frame is None:
                continue
            self.samples += 1
            seen = set()
            first = True
            while frame is not None:
                code = frame.f_code
                key = f"{code.co_filename.rsplit('/', 1)[-1]}:{code.co_name}"
                if first:
                    self.inner[key] += 1
                    first = False
                if key not in seen:
                    self.any[key] += 1
                    seen.add(key)
                frame = frame.f_back

    def report(self, top: int = 8) -> str:
        inner = ", ".join(f"{k}={v}" for k, v in self.inner.most_common(top))
        cum = ", ".join(f"{k}={v}" for k, v in self.any.most_common(top + 6))
        return f"samples={self.samples} inner[{inner}] cum[{cum}]"
