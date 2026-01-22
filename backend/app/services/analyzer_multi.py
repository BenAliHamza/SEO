from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple

from backend.app.core.config import DATA_DIR
from backend.app.models.schemas import AnalyzerReport
from backend.app.services.analyzer_core import StatsAccumulator, parse_log_line
from backend.app.utils.timing import Stopwatch


def _dataset_path(dataset_id: str) -> Path:
    p = DATA_DIR / dataset_id
    if not p.exists() or not p.is_dir():
        raise FileNotFoundError(f"Dataset not found: {p}")
    return p


def _analyze_one_file(fp: Path) -> StatsAccumulator:
    acc = StatsAccumulator()
    with fp.open("r", encoding="utf-8") as f:
        for line in f:
            acc.add_record(parse_log_line(line))
    return acc


def analyze_dataset_multi(dataset_id: str, thread_count: int) -> Tuple[int, AnalyzerReport]:
    """
    Multi-thread analysis (thread pool).
    Strategy:
      - each thread processes whole files into a LOCAL StatsAccumulator
      - main thread merges all accumulators (no shared-state locks needed)
    Returns: (timing_ms, report)
    """
    if thread_count < 1:
        raise ValueError("thread_count must be >= 1")

    ds_path = _dataset_path(dataset_id)
    log_files: List[Path] = sorted(ds_path.glob("file_*.log"))
    if not log_files:
        raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

    sw = Stopwatch()
    sw.start()

    final_acc = StatsAccumulator()

    # Use at most number of files to avoid useless extra threads
    workers = min(thread_count, len(log_files))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_analyze_one_file, fp) for fp in log_files]
        for fut in as_completed(futures):
            part = fut.result()
            final_acc.merge(part)

    timing_ms = sw.stop().elapsed_ms
    return timing_ms, final_acc.to_report()
