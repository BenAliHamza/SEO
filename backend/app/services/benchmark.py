from __future__ import annotations

import statistics
from typing import Dict, List

from backend.app.models.schemas import (
    BarChartData,
    BenchmarkMode,
    BenchmarkRequest,
    BenchmarkResponse,
    BenchmarkStats,
    LineChartData,
)
from backend.app.services.analyzer_mono import analyze_dataset_mono
from backend.app.services.analyzer_multi import analyze_dataset_multi
from backend.app.services.analyzer_process import analyze_dataset_process


def _mean_std(times_ms: List[float]) -> tuple[float, float]:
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


def run_benchmark(req: BenchmarkRequest) -> BenchmarkResponse:
    thread_counts = _normalize_counts(req.thread_counts, default=[1, 2, 4, 8])
    process_counts = _normalize_counts(req.process_counts, default=[1, 2, 4, 8])

    mode: BenchmarkMode = req.mode

    mono_stats: BenchmarkStats | None = None
    multi_by_threads: Dict[int, BenchmarkStats] = {}
    process_by_workers: Dict[int, BenchmarkStats] = {}

    line_threads = LineChartData(thread_counts=[], means_ms=[], stds_ms=[])
    line_process = LineChartData(thread_counts=[], means_ms=[], stds_ms=[])
    bar = BarChartData(labels=[], means_ms=[], stds_ms=[])

    if mode in ("mono", "both", "all"):
        times: List[float] = []
        for _ in range(req.runs):
            t_ms, _report = analyze_dataset_mono(req.dataset_id)
            times.append(float(t_ms))
        mono_stats = _stats(times)

    if mode in ("multi", "both", "all"):
        for tc in thread_counts:
            times = []
            for _ in range(req.runs):
                t_ms, _report = analyze_dataset_multi(req.dataset_id, tc)
                times.append(float(t_ms))
            multi_by_threads[tc] = _stats(times)

        for tc in thread_counts:
            st = multi_by_threads[tc]
            line_threads.thread_counts.append(tc)
            line_threads.means_ms.append(st.mean_ms)
            line_threads.stds_ms.append(st.std_ms)

    if mode in ("process", "all"):
        for pc in process_counts:
            times = []
            for _ in range(req.runs):
                t_ms, _report = analyze_dataset_process(req.dataset_id, pc)
                times.append(float(t_ms))
            process_by_workers[pc] = _stats(times)

        for pc in process_counts:
            st = process_by_workers[pc]
            line_process.thread_counts.append(pc)
            line_process.means_ms.append(st.mean_ms)
            line_process.stds_ms.append(st.std_ms)

    # Plot-ready bar chart
    if mode == "mono" and mono_stats:
        bar.labels = ["mono"]
        bar.means_ms = [mono_stats.mean_ms]
        bar.stds_ms = [mono_stats.std_ms]

    elif mode == "multi" and multi_by_threads:
        best_tc = max(thread_counts)
        st = multi_by_threads[best_tc]
        bar.labels = [f"threads({best_tc})"]
        bar.means_ms = [st.mean_ms]
        bar.stds_ms = [st.std_ms]

    elif mode == "process" and process_by_workers:
        best_pc = max(process_counts)
        st = process_by_workers[best_pc]
        bar.labels = [f"process({best_pc})"]
        bar.means_ms = [st.mean_ms]
        bar.stds_ms = [st.std_ms]

    elif mode == "both" and mono_stats and multi_by_threads:
        best_tc = max(thread_counts)
        st = multi_by_threads[best_tc]
        bar.labels = ["mono", f"threads({best_tc})"]
        bar.means_ms = [mono_stats.mean_ms, st.mean_ms]
        bar.stds_ms = [mono_stats.std_ms, st.std_ms]

    elif mode == "all" and mono_stats and multi_by_threads and process_by_workers:
        best_tc = max(thread_counts)
        best_pc = max(process_counts)
        st_t = multi_by_threads[best_tc]
        st_p = process_by_workers[best_pc]
        bar.labels = ["mono", f"threads({best_tc})", f"process({best_pc})"]
        bar.means_ms = [mono_stats.mean_ms, st_t.mean_ms, st_p.mean_ms]
        bar.stds_ms = [mono_stats.std_ms, st_t.std_ms, st_p.std_ms]

    return BenchmarkResponse(
        mode=mode,
        mono=mono_stats,
        multi_by_threads=multi_by_threads,
        process_by_workers=process_by_workers,
        bar_chart=bar,
        line_chart=line_threads,
        process_line_chart=line_process,
    )
