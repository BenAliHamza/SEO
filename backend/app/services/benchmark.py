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


def _mean_std(times_ms: List[float]) -> tuple[float, float]:
    if not times_ms:
        return 0.0, 0.0
    mean = float(statistics.mean(times_ms))
    std = float(statistics.stdev(times_ms)) if len(times_ms) >= 2 else 0.0
    return mean, std


def _stats(times_ms: List[float]) -> BenchmarkStats:
    mean, std = _mean_std(times_ms)
    return BenchmarkStats(mean_ms=mean, std_ms=std, runs_ms=[float(x) for x in times_ms])


def run_benchmark(req: BenchmarkRequest) -> BenchmarkResponse:
    # Normalize thread counts
    thread_counts = sorted({int(x) for x in req.thread_counts if int(x) >= 1})
    if not thread_counts:
        thread_counts = [1, 2, 4, 8]

    mode: BenchmarkMode = req.mode

    mono_stats: BenchmarkStats | None = None
    multi_by_threads: Dict[int, BenchmarkStats] = {}
    line = LineChartData(thread_counts=[], means_ms=[], stds_ms=[])
    bar = BarChartData(labels=[], means_ms=[], stds_ms=[])

    if mode in ("mono", "both"):
        times: List[float] = []
        for _ in range(req.runs):
            t_ms, _report = analyze_dataset_mono(req.dataset_id)
            times.append(float(t_ms))
        mono_stats = _stats(times)

    if mode in ("multi", "both"):
        for tc in thread_counts:
            times: List[float] = []
            for _ in range(req.runs):
                t_ms, _report = analyze_dataset_multi(req.dataset_id, tc)
                times.append(float(t_ms))
            multi_by_threads[tc] = _stats(times)

        # Plot-ready line chart: scalability
        for tc in thread_counts:
            st = multi_by_threads[tc]
            line.thread_counts.append(tc)
            line.means_ms.append(st.mean_ms)
            line.stds_ms.append(st.std_ms)

    # Plot-ready bar chart:
    # If both, compare mono vs multi at max(thread_counts)
    if mode == "mono" and mono_stats:
        bar.labels = ["mono"]
        bar.means_ms = [mono_stats.mean_ms]
        bar.stds_ms = [mono_stats.std_ms]
    elif mode == "multi" and multi_by_threads:
        best_tc = max(thread_counts)
        st = multi_by_threads[best_tc]
        bar.labels = [f"multi({best_tc})"]
        bar.means_ms = [st.mean_ms]
        bar.stds_ms = [st.std_ms]
    elif mode == "both" and mono_stats and multi_by_threads:
        best_tc = max(thread_counts)
        st = multi_by_threads[best_tc]
        bar.labels = ["mono", f"multi({best_tc})"]
        bar.means_ms = [mono_stats.mean_ms, st.mean_ms]
        bar.stds_ms = [mono_stats.std_ms, st.std_ms]

    return BenchmarkResponse(
        mode=mode,
        mono=mono_stats,
        multi_by_threads=multi_by_threads,
        bar_chart=bar,
        line_chart=line,
    )
