from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass(frozen=True)
class TimingResult:
    elapsed_ms: int


class Stopwatch:
    """
    Simple monotonic stopwatch using perf_counter.
    """
    def __init__(self) -> None:
        self._t0: float | None = None

    def start(self) -> None:
        self._t0 = time.perf_counter()

    def stop(self) -> TimingResult:
        if self._t0 is None:
            raise RuntimeError("Stopwatch was not started")
        t1 = time.perf_counter()
        elapsed_ms = int(round((t1 - self._t0) * 1000))
        return TimingResult(elapsed_ms=elapsed_ms)
