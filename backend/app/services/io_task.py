from __future__ import annotations

import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from backend.app.models.schemas import IOTaskMonoRequest, IOTaskResponse, IOTaskThreadsRequest


def _io_unit(*, delay_s: float, payload: bytes) -> None:
    if delay_s > 0:
        time.sleep(delay_s)

    if payload:
        with tempfile.TemporaryFile() as f:
            f.write(payload)
            f.flush()


def _throughput(tasks: int, timing_ms: int) -> float:
    if tasks <= 0:
        return 0.0
    if timing_ms <= 0:
        return float(tasks)
    return float(tasks) / (float(timing_ms) / 1000.0)


def run_io_mono(req: IOTaskMonoRequest) -> IOTaskResponse:
    if req.tasks < 1:
        raise ValueError("tasks must be >= 1")
    if req.io_delay_ms < 0:
        raise ValueError("io_delay_ms must be >= 0")
    if req.payload_kb < 0:
        raise ValueError("payload_kb must be >= 0")

    payload = b"x" * (int(req.payload_kb) * 1024)
    delay_s = float(req.io_delay_ms) / 1000.0

    t0 = time.perf_counter()
    for _ in range(req.tasks):
        _io_unit(delay_s=delay_s, payload=payload)
    timing_ms = int(round((time.perf_counter() - t0) * 1000))

    return IOTaskResponse(
        tasks=req.tasks,
        thread_count=1,
        timing_ms=timing_ms,
        throughput_tasks_per_s=_throughput(req.tasks, timing_ms),
    )


def run_io_threads(req: IOTaskThreadsRequest) -> IOTaskResponse:
    if req.tasks < 1:
        raise ValueError("tasks must be >= 1")
    if req.thread_count < 1:
        raise ValueError("thread_count must be >= 1")
    if req.io_delay_ms < 0:
        raise ValueError("io_delay_ms must be >= 0")
    if req.payload_kb < 0:
        raise ValueError("payload_kb must be >= 0")

    payload = b"x" * (int(req.payload_kb) * 1024)
    delay_s = float(req.io_delay_ms) / 1000.0

    workers = min(int(req.thread_count), int(req.tasks))

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_io_unit, delay_s=delay_s, payload=payload) for _ in range(req.tasks)]
        for fut in futures:
            fut.result()
    timing_ms = int(round((time.perf_counter() - t0) * 1000))

    return IOTaskResponse(
        tasks=req.tasks,
        thread_count=workers,
        timing_ms=timing_ms,
        throughput_tasks_per_s=_throughput(req.tasks, timing_ms),
    )
