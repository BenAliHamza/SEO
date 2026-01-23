from __future__ import annotations

import multiprocessing as mp
import threading
import time
from dataclasses import dataclass

from backend.app.models.schemas import (
    DeadlockDemoCaseResult,
    DeadlockDemoRequest,
    DeadlockDemoResponse,
)


@dataclass(frozen=True)
class _ChildResult:
    deadlocked: bool
    timing_ms: int


def _deadlock_child(*, iterations: int, hold_ms: int, timeout_ms: int, fixed: bool, q: mp.Queue) -> None:
    lock_a = threading.Lock()
    lock_b = threading.Lock()

    barrier = threading.Barrier(3)

    def worker(order: int) -> None:
        barrier.wait()
        for _ in range(iterations):
            if fixed:
                first, second = lock_a, lock_b
            else:
                first, second = (lock_a, lock_b) if order == 0 else (lock_b, lock_a)

            first.acquire()
            try:
                if hold_ms > 0:
                    time.sleep(hold_ms / 1000.0)

                second.acquire()
                try:
                    pass
                finally:
                    second.release()
            finally:
                first.release()

    t1 = threading.Thread(target=worker, args=(0,), daemon=True)
    t2 = threading.Thread(target=worker, args=(1,), daemon=True)

    t1.start()
    t2.start()

    barrier.wait()
    t0 = time.perf_counter()

    timeout_s = max(0.05, timeout_ms / 1000.0)

    t1.join(timeout=timeout_s)
    t2.join(timeout=timeout_s)

    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    deadlocked = t1.is_alive() or t2.is_alive()

    q.put(_ChildResult(deadlocked=deadlocked, timing_ms=elapsed_ms))


def _run_in_process(*, iterations: int, hold_ms: int, timeout_ms: int, fixed: bool) -> _ChildResult:
    ctx = mp.get_context("spawn")
    q: mp.Queue = ctx.Queue(maxsize=1)

    p = ctx.Process(
        target=_deadlock_child,
        kwargs={
            "iterations": iterations,
            "hold_ms": hold_ms,
            "timeout_ms": timeout_ms,
            "fixed": fixed,
            "q": q,
        },
        daemon=True,
    )

    p.start()

    # Give child up to timeout_ms + small buffer to report.
    wait_s = (timeout_ms / 1000.0) + 0.25

    try:
        res = q.get(timeout=wait_s)
        p.join(timeout=0.2)
        return _ChildResult(deadlocked=bool(res.deadlocked), timing_ms=int(res.timing_ms))
    except Exception:
        # Child likely stuck; kill and report deadlock.
        if p.is_alive():
            p.kill()
            p.join(timeout=0.5)
        return _ChildResult(deadlocked=True, timing_ms=int(timeout_ms))


def run_deadlock_demo(req: DeadlockDemoRequest) -> DeadlockDemoResponse:
    if req.iterations < 1:
        raise ValueError("iterations must be >= 1")
    if req.hold_ms < 0:
        raise ValueError("hold_ms must be >= 0")
    if req.timeout_ms < 50:
        raise ValueError("timeout_ms must be >= 50")

    buggy = _run_in_process(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        fixed=False,
    )
    fixed = _run_in_process(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        fixed=True,
    )

    return DeadlockDemoResponse(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        buggy=DeadlockDemoCaseResult(deadlocked=buggy.deadlocked, timing_ms=buggy.timing_ms),
        fixed=DeadlockDemoCaseResult(deadlocked=fixed.deadlocked, timing_ms=fixed.timing_ms),
    )
