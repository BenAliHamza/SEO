from __future__ import annotations

import os
import threading
import time
from typing import List, Optional

import psutil

from backend.app.models.schemas import ResourceSample


class ResourceMonitor:
    """
    Samples CPU% and RSS memory over time.

    - If include_children=False: samples only this process.
    - If include_children=True: aggregates this process + all child processes.
      (Useful for ProcessPool demos: otherwise CPU chart looks "too low".)
    """

    def __init__(self, interval_s: float = 0.2, *, include_children: bool = False) -> None:
        if interval_s <= 0:
            raise ValueError("interval_s must be > 0")
        self._interval_s = interval_s
        self._include_children = include_children
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._samples: List[ResourceSample] = []
        self._t0: Optional[float] = None
        self._proc = psutil.Process(os.getpid())

    def start(self) -> None:
        if self._thread is not None:
            return
        self._t0 = time.monotonic()

        # Prime cpu_percent (first call is meaningless)
        self._proc.cpu_percent(interval=None)

        if self._include_children:
            for ch in self._proc.children(recursive=True):
                try:
                    ch.cpu_percent(interval=None)
                except psutil.NoSuchProcess:
                    continue

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> List[ResourceSample]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        return list(self._samples)

    def _run(self) -> None:
        while not self._stop.is_set():
            time.sleep(self._interval_s)

            if self._t0 is None:
                continue

            t_ms = int(round((time.monotonic() - self._t0) * 1000))

            cpu = 0.0
            rss_bytes = 0

            try:
                cpu += float(self._proc.cpu_percent(interval=None))
                rss_bytes += int(self._proc.memory_info().rss)
            except psutil.NoSuchProcess:
                cpu = 0.0
                rss_bytes = 0

            if self._include_children:
                for ch in self._proc.children(recursive=True):
                    try:
                        cpu += float(ch.cpu_percent(interval=None))
                        rss_bytes += int(ch.memory_info().rss)
                    except psutil.NoSuchProcess:
                        continue

            rss_mb = float(rss_bytes) / (1024 * 1024)

            self._samples.append(
                ResourceSample(
                    t_ms=t_ms,
                    cpu_percent=cpu,
                    rss_mb=rss_mb,
                )
            )
