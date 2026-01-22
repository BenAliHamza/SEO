from __future__ import annotations

import threading
import time

from backend.app.models.schemas import RaceDemoCaseResult, RaceDemoRequest, RaceDemoResponse


def _run_counter(thread_count: int, iterations: int, yield_every: int, *, use_lock: bool) -> RaceDemoCaseResult:
    if thread_count < 1:
        raise ValueError("thread_count must be >= 1")
    if iterations < 1:
        raise ValueError("iterations must be >= 1")
    if yield_every < 0:
        raise ValueError("yield_every must be >= 0")

    counter = 0
    counter_lock = threading.Lock() if use_lock else None

    barrier = threading.Barrier(thread_count + 1)

    def worker() -> None:
        nonlocal counter
        barrier.wait()

        if use_lock:
            assert counter_lock is not None
            for i in range(iterations):
                if yield_every > 0 and (i % yield_every) == 0:
                    time.sleep(0)
                with counter_lock:
                    v = counter
                    counter = v + 1
            return

        for i in range(iterations):
            v = counter
            if yield_every > 0 and (i % yield_every) == 0:
                time.sleep(0)
            counter = v + 1

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(thread_count)]
    for t in threads:
        t.start()

    barrier.wait()
    t0 = time.perf_counter()

    for t in threads:
        t.join()

    timing_ms = int(round((time.perf_counter() - t0) * 1000))
    return RaceDemoCaseResult(value=int(counter), timing_ms=timing_ms)


def run_race_demo(req: RaceDemoRequest) -> RaceDemoResponse:
    buggy = _run_counter(req.thread_count, req.iterations, req.yield_every, use_lock=False)
    fixed = _run_counter(req.thread_count, req.iterations, req.yield_every, use_lock=True)

    expected = int(req.thread_count) * int(req.iterations)

    return RaceDemoResponse(
        thread_count=req.thread_count,
        iterations=req.iterations,
        yield_every=req.yield_every,
        expected=expected,
        buggy=buggy,
        fixed=fixed,
    )
