from __future__ import annotations

from pathlib import Path
from typing import Tuple

from backend.app.core.config import DATA_DIR
from backend.app.models.schemas import AnalyzerReport
from backend.app.services.analyzer_core import StatsAccumulator, parse_log_line
from backend.app.utils.timing import Stopwatch


def _dataset_path(dataset_id: str) -> Path:
    p = DATA_DIR / dataset_id
    if not p.exists() or not p.is_dir():
        raise FileNotFoundError(f"Dataset not found: {p}")
    return p


def analyze_dataset_mono(dataset_id: str) -> Tuple[int, AnalyzerReport]:
    """
    Sequential (mono-thread) analysis.
    Returns: (timing_ms, report)
    """
    ds_path = _dataset_path(dataset_id)

    sw = Stopwatch()
    sw.start()

    acc = StatsAccumulator()

    log_files = sorted(ds_path.glob("file_*.log"))
    if not log_files:
        raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

    for fp in log_files:
        with fp.open("r", encoding="utf-8") as f:
            for line in f:
                acc.add_record(parse_log_line(line))

    timing_ms = sw.stop().elapsed_ms
    return timing_ms, acc.to_report()
