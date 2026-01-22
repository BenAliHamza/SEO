from __future__ import annotations

import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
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


def _analyze_one_file(fp_str: str) -> StatsAccumulator:
    fp = Path(fp_str)
    acc = StatsAccumulator()
    with fp.open("r", encoding="utf-8") as f:
        for line in f:
            acc.add_record(parse_log_line(line))
    return acc


def analyze_dataset_process(dataset_id: str, process_count: int) -> Tuple[int, AnalyzerReport]:
    """
    Multi-process analysis (ProcessPool).
    True parallelism for CPU-bound parsing (bypasses the GIL).
    Returns: (timing_ms, report)
    """
    if process_count < 1:
        raise ValueError("process_count must be >= 1")

    ds_path = _dataset_path(dataset_id)
    log_files: List[Path] = sorted(ds_path.glob("file_*.log"))
    if not log_files:
        raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

    sw = Stopwatch()
    sw.start()

    final_acc = StatsAccumulator()
    workers = min(process_count, len(log_files))

    ctx = mp.get_context("spawn")

    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
        futures = [pool.submit(_analyze_one_file, str(fp)) for fp in log_files]
        for fut in as_completed(futures):
            part = fut.result()
            final_acc.merge(part)

    timing_ms = sw.stop().elapsed_ms
    return timing_ms, final_acc.to_report()
