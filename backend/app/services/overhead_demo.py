from __future__ import annotations

import multiprocessing as mp
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Dict, List, Tuple

from backend.app.models.schemas import (
    BenchmarkStats,
    OverheadDemoRequest,
    OverheadDemoResponse,
)


def _mean_std(times_ms: List[float]) -> Tuple[float, float]:
    if not times_ms:
        return 0.0, 0.0
    mean = float(statistics.mean(times_ms))
    std = float(statistics.stdev(times_ms)) if len(times_ms) >= 2 else 0.0
    return mean, std


def _stats(times_ms: List[float]) -> BenchmarkStats:
    mean, std = _mean_std(times_ms)
    return BenchmarkStats(mean_ms=mean, std_ms=std, runs_ms=[float(x) for x in times_ms])


def _normalize_counts(values: List[int], *, default: List[int]) -> List[int]:
    try:
        cleaned = sorted({int(x) for x in values if int(x) >= 1})
        return cleaned if cleaned else list(default)
    except Exception:
        return list(default)


def _cpu_work(work_iterations: int) -> int:
    x = 0
    for i in range(work_iterations):
        x = (x * 1664525 + 1013904223 + i) & 0xFFFFFFFF
    return x


def _thread_chunk(task_count: int, work_iterations: int) -> int:
    x = 0
    for _ in range(task_count):
        x ^= _cpu_work(work_iterations)
    return x


def _process_chunk(args: tuple[int, int]) -> int:
    task_count, work_iterations = args
    return _thread_chunk(task_count, work_iterations)


def _split_tasks(tasks: int, workers: int) -> List[int]:
    workers = max(1, workers)
    base = tasks // workers
    rem = tasks % workers
    chunks: List[int] = []
    for i in range(workers):
        chunks.append(base + (1 if i < rem else 0))
    return [c for c in chunks if c > 0]


def _run_mono(tasks: int, work_iterations: int) -> int:
    t0 = time.perf_counter()
    _thread_chunk(tasks, work_iterations)
    return int(round((time.perf_counter() - t0) * 1000))


def _run_threads(tasks: int, work_iterations: int, thread_count: int) -> int:
    workers = min(max(1, int(thread_count)), int(tasks))
    chunks = _split_tasks(tasks, workers)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_thread_chunk, c, work_iterations) for c in chunks]
        for fut in futures:
            fut.result()
    return int(round((time.perf_counter() - t0) * 1000))


def _run_process(tasks: int, work_iterations: int, process_count: int) -> int:
    workers = min(max(1, int(process_count)), int(tasks))
    chunks = _split_tasks(tasks, workers)

    ctx = mp.get_context("spawn")

    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
        futures = [pool.submit(_process_chunk, (c, work_iterations)) for c in chunks]
        for fut in futures:
            fut.result()
    return int(round((time.perf_counter() - t0) * 1000))


def run_overhead_demo(req: OverheadDemoRequest) -> OverheadDemoResponse:
    if req.tasks < 1:
        raise ValueError("tasks must be >= 1")
    if req.work_iterations < 0:
        raise ValueError("work_iterations must be >= 0")
    if req.runs < 1:
        raise ValueError("runs must be >= 1")

    thread_counts = _normalize_counts(req.thread_counts, default=[1, 2, 4, 8])
    process_counts = _normalize_counts(req.process_counts, default=[1, 2, 4, 8])

    mono_times: List[float] = []
    threads_by_workers: Dict[int, List[float]] = {tc: [] for tc in thread_counts}
    process_by_workers: Dict[int, List[float]] = {pc: [] for pc in process_counts}

    for _ in range(req.runs):
        mono_times.append(float(_run_mono(req.tasks, req.work_iterations)))

        for tc in thread_counts:
            threads_by_workers[tc].append(float(_run_threads(req.tasks, req.work_iterations, tc)))

        for pc in process_counts:
            process_by_workers[pc].append(float(_run_process(req.tasks, req.work_iterations, pc)))

    return OverheadDemoResponse(
        tasks=req.tasks,
        work_iterations=req.work_iterations,
        runs=req.runs,
        mono=_stats(mono_times),
        threads_by_workers={k: _stats(v) for k, v in threads_by_workers.items()},
        process_by_workers={k: _stats(v) for k, v in process_by_workers.items()},
    )
