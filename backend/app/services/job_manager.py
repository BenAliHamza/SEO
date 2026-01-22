from __future__ import annotations

import json
import multiprocessing as mp
import threading
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from backend.app.core.config import DATA_DIR
from backend.app.models.schemas import (
    AnalyzerReport,
    JobResultResponse,
    JobState,
    JobStatusResponse,
    ResourceSample,
)
from backend.app.services.analyzer_core import StatsAccumulator, parse_log_line
from backend.app.services.resource_monitor import ResourceMonitor


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _dataset_path(dataset_id: str) -> Path:
    p = DATA_DIR / dataset_id
    if not p.exists() or not p.is_dir():
        raise FileNotFoundError(f"Dataset not found: {p}")
    return p


def _read_dataset_meta(ds_path: Path) -> dict:
    meta_path = ds_path / "meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _estimate_total_lines_fallback(meta: dict, log_files: list[Path]) -> int:
    """
    Fallback estimate when meta.json doesn't provide total_lines.
    Prefer generator metadata (files_count * lines_per_file) if present.
    Otherwise use a rough file-size heuristic (overestimates a bit to avoid early 100%).
    """
    try:
        files_count = int(meta.get("files_count", 0))
        lpf = int(meta.get("lines_per_file", 0))
        if files_count > 0 and lpf > 0:
            return max(0, files_count * lpf)
    except Exception:
        pass

    # heuristic: assume ~70 bytes/line and overestimate by +15%
    try:
        total_bytes = sum(fp.stat().st_size for fp in log_files)
        if total_bytes <= 0:
            return 0
        est = int((total_bytes / 70.0) * 1.15)
        return max(0, est)
    except Exception:
        return 0


def _compute_update_every_lines(total_lines_estimate: int, *, target_updates: int = 300) -> int:
    """
    Choose a progress update granularity.
    - target_updates ≈ how many progress "ticks" we want.
    - clamp to avoid extremely frequent locking.
    """
    if total_lines_estimate <= 0:
        return 1_000
    target_updates = max(50, int(target_updates))
    return max(250, int(total_lines_estimate // target_updates))


@dataclass
class _Job:
    job_id: str
    state: JobState = "queued"

    # progress
    progress_percent: float = 0.0
    processed_lines: int = 0
    total_lines_estimate: int = 0

    processed_files: int = 0
    total_files: int = 0

    # timing/status
    started_at: Optional[str] = None
    _start_monotonic: Optional[float] = None
    timing_ms: int = 0

    # output
    report: Optional[AnalyzerReport] = None
    error_message: Optional[str] = None
    resource_samples: list[ResourceSample] = field(default_factory=list)

    # context
    mode: str = "mono"
    dataset_id: str = ""
    thread_count: int = 1
    process_count: int = 1


_jobs: Dict[str, _Job] = {}
_lock = threading.Lock()


def _set_running(job: _Job) -> None:
    job.state = "running"
    job.started_at = _now_iso()
    job._start_monotonic = time.monotonic()
    job.progress_percent = 0.0


def _set_done(job: _Job, timing_ms: int, report: AnalyzerReport) -> None:
    job.state = "done"
    job.timing_ms = timing_ms
    job.report = report
    job.progress_percent = 100.0


def _set_error(job: _Job, msg: str) -> None:
    job.state = "error"
    job.error_message = msg
    job.progress_percent = 0.0


def _elapsed_ms(job: _Job) -> int:
    if job._start_monotonic is None:
        return 0
    return int(round((time.monotonic() - job._start_monotonic) * 1000))


def _progress_update_locked(job: _Job) -> None:
    if job.total_lines_estimate > 0:
        job.progress_percent = min(100.0, (job.processed_lines / job.total_lines_estimate) * 100.0)
    else:
        # If we truly have no estimate, still show some progress via files.
        if job.total_files > 0:
            job.progress_percent = min(99.0, (job.processed_files / job.total_files) * 100.0)
        else:
            job.progress_percent = 0.0


def _analyze_one_file(fp: Path) -> Tuple[StatsAccumulator, int]:
    acc = StatsAccumulator()
    lines = 0
    with fp.open("r", encoding="utf-8") as f:
        for line in f:
            acc.add_record(parse_log_line(line))
            lines += 1
    return acc, lines


def _analyze_one_file_return_acc(fp_str: str) -> StatsAccumulator:
    fp = Path(fp_str)
    acc = StatsAccumulator()
    with fp.open("r", encoding="utf-8") as f:
        for line in f:
            acc.add_record(parse_log_line(line))
    return acc


def _run_mono(job_id: str) -> None:
    with _lock:
        job = _jobs[job_id]

    monitor = ResourceMonitor(interval_s=0.2)

    success = False
    timing_ms = 0
    report: Optional[AnalyzerReport] = None
    err_msg: Optional[str] = None

    estimate_from_meta = False

    try:
        ds_path = _dataset_path(job.dataset_id)
        meta = _read_dataset_meta(ds_path)

        log_files = sorted(ds_path.glob("file_*.log"))
        if not log_files:
            raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

        total_files = len(log_files)

        total_lines_meta = int(meta.get("total_lines", 0)) if meta else 0
        if total_lines_meta > 0:
            total_lines_est = total_lines_meta
            estimate_from_meta = True
        else:
            total_lines_est = _estimate_total_lines_fallback(meta, log_files)

        update_every_lines = _compute_update_every_lines(total_lines_est, target_updates=250)

        with _lock:
            _set_running(job)
            job.total_files = total_files
            job.total_lines_estimate = max(0, total_lines_est)
            job.processed_files = 0
            job.processed_lines = 0
            _progress_update_locked(job)

        monitor.start()
        t0 = time.perf_counter()

        final_acc = StatsAccumulator()
        processed_lines_local = 0
        processed_files_local = 0

        for fp in log_files:
            with fp.open("r", encoding="utf-8") as f:
                for line in f:
                    final_acc.add_record(parse_log_line(line))
                    processed_lines_local += 1

                    if processed_lines_local % update_every_lines == 0:
                        with _lock:
                            job.processed_lines = processed_lines_local
                            _progress_update_locked(job)

            processed_files_local += 1
            with _lock:
                job.processed_files = processed_files_local
                job.processed_lines = processed_lines_local
                _progress_update_locked(job)

        timing_ms = int(round((time.perf_counter() - t0) * 1000))
        report = final_acc.to_report()
        success = True

    except Exception as e:
        err_msg = str(e)

    finally:
        samples = monitor.stop()
        with _lock:
            job.resource_samples = samples
            if success and report is not None:
                # If estimate wasn't from meta, set total to the real final lines for accurate UI totals.
                if not estimate_from_meta:
                    job.total_lines_estimate = job.processed_lines
                else:
                    # ensure 100% at end
                    job.processed_lines = max(job.processed_lines, job.total_lines_estimate)

                _progress_update_locked(job)
                _set_done(job, timing_ms, report)
            else:
                _set_error(job, err_msg or "Unknown error")


def _run_multi(job_id: str) -> None:
    with _lock:
        job = _jobs[job_id]

    monitor = ResourceMonitor(interval_s=0.2)

    success = False
    timing_ms = 0
    report: Optional[AnalyzerReport] = None
    err_msg: Optional[str] = None

    estimate_from_meta = False

    try:
        ds_path = _dataset_path(job.dataset_id)
        meta = _read_dataset_meta(ds_path)

        log_files = sorted(ds_path.glob("file_*.log"))
        if not log_files:
            raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

        total_files = len(log_files)

        total_lines_meta = int(meta.get("total_lines", 0)) if meta else 0
        if total_lines_meta > 0:
            total_lines_est = total_lines_meta
            estimate_from_meta = True
        else:
            total_lines_est = _estimate_total_lines_fallback(meta, log_files)

        update_every_lines = _compute_update_every_lines(total_lines_est, target_updates=600)

        workers = min(max(1, job.thread_count), total_files)

        with _lock:
            _set_running(job)
            job.total_files = total_files
            job.total_lines_estimate = max(0, total_lines_est)
            job.processed_files = 0
            job.processed_lines = 0
            _progress_update_locked(job)

        progress_lock = threading.Lock()
        processed_lines_shared = 0

        last_emit_monotonic = 0.0
        emit_every_s = 0.12

        def report_progress(n: int) -> None:
            nonlocal processed_lines_shared, last_emit_monotonic
            if n <= 0:
                return

            now = time.monotonic()
            should_emit = False

            with progress_lock:
                processed_lines_shared += n
                current = processed_lines_shared
                if (now - last_emit_monotonic) >= emit_every_s:
                    last_emit_monotonic = now
                    should_emit = True

            if should_emit:
                with _lock:
                    job.processed_lines = current
                    _progress_update_locked(job)

        def analyze_file_with_progress(fp: Path) -> StatsAccumulator:
            acc = StatsAccumulator()
            chunk = 0

            with fp.open("r", encoding="utf-8") as f:
                for line in f:
                    acc.add_record(parse_log_line(line))
                    chunk += 1
                    if chunk >= update_every_lines:
                        report_progress(chunk)
                        chunk = 0

            if chunk > 0:
                report_progress(chunk)

            return acc

        monitor.start()
        t0 = time.perf_counter()

        final_acc = StatsAccumulator()
        processed_files_local = 0

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(analyze_file_with_progress, fp) for fp in log_files]
            for fut in as_completed(futures):
                part = fut.result()
                final_acc.merge(part)

                processed_files_local += 1
                with _lock:
                    job.processed_files = processed_files_local
                    _progress_update_locked(job)

        with progress_lock:
            final_lines = processed_lines_shared

        with _lock:
            job.processed_lines = final_lines
            _progress_update_locked(job)

        timing_ms = int(round((time.perf_counter() - t0) * 1000))
        report = final_acc.to_report()
        success = True

    except Exception as e:
        err_msg = str(e)

    finally:
        samples = monitor.stop()
        with _lock:
            job.resource_samples = samples
            if success and report is not None:
                if not estimate_from_meta:
                    job.total_lines_estimate = job.processed_lines
                else:
                    job.processed_lines = max(job.processed_lines, job.total_lines_estimate)

                _progress_update_locked(job)
                _set_done(job, timing_ms, report)
            else:
                _set_error(job, err_msg or "Unknown error")


def _run_process(job_id: str) -> None:
    with _lock:
        job = _jobs[job_id]

    # include_children=True is the key for meaningful CPU/RAM charts in process mode
    monitor = ResourceMonitor(interval_s=0.2, include_children=True)

    success = False
    timing_ms = 0
    report: Optional[AnalyzerReport] = None
    err_msg: Optional[str] = None

    estimate_from_meta = False

    try:
        ds_path = _dataset_path(job.dataset_id)
        meta = _read_dataset_meta(ds_path)

        log_files = sorted(ds_path.glob("file_*.log"))
        if not log_files:
            raise FileNotFoundError(f"No log files found in dataset: {ds_path}")

        total_files = len(log_files)

        total_lines_meta = int(meta.get("total_lines", 0)) if meta else 0
        if total_lines_meta > 0:
            total_lines_est = total_lines_meta
            estimate_from_meta = True
        else:
            total_lines_est = _estimate_total_lines_fallback(meta, log_files)

        # For process mode, we usually update by completed files (cheap + stable).
        # Use lines_per_file if present to estimate processed_lines smoothly.
        lines_per_file_meta = 0
        try:
            lines_per_file_meta = int(meta.get("lines_per_file", 0)) if meta else 0
        except Exception:
            lines_per_file_meta = 0

        avg_lines_per_file = 0
        if total_files > 0 and total_lines_est > 0:
            avg_lines_per_file = max(1, int(total_lines_est // total_files))

        lines_per_file_est = lines_per_file_meta if lines_per_file_meta > 0 else avg_lines_per_file

        workers = min(max(1, job.process_count), total_files)

        with _lock:
            _set_running(job)
            job.total_files = total_files
            job.total_lines_estimate = max(0, total_lines_est)
            job.processed_files = 0
            job.processed_lines = 0
            _progress_update_locked(job)

        monitor.start()
        t0 = time.perf_counter()

        final_acc = StatsAccumulator()
        processed_files_local = 0

        ctx = mp.get_context("spawn")

        with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
            futures = [pool.submit(_analyze_one_file_return_acc, str(fp)) for fp in log_files]

            for fut in as_completed(futures):
                part = fut.result()
                final_acc.merge(part)

                processed_files_local += 1

                # Estimate processed_lines in a stable, monotonic way.
                # (We can't cheaply stream per-line progress across processes.)
                est_lines = 0
                if job.total_lines_estimate > 0 and lines_per_file_est > 0:
                    est_lines = min(job.total_lines_estimate, processed_files_local * lines_per_file_est)

                with _lock:
                    job.processed_files = processed_files_local
                    if est_lines > 0:
                        job.processed_lines = est_lines
                    _progress_update_locked(job)

        timing_ms = int(round((time.perf_counter() - t0) * 1000))
        report = final_acc.to_report()
        success = True

    except Exception as e:
        err_msg = str(e)

    finally:
        samples = monitor.stop()
        with _lock:
            job.resource_samples = samples
            if success and report is not None:
                # lock totals to real values if meta wasn't reliable
                if not estimate_from_meta:
                    job.total_lines_estimate = report.total_lines
                job.processed_lines = max(job.processed_lines, job.total_lines_estimate)
                _progress_update_locked(job)
                _set_done(job, timing_ms, report)
            else:
                _set_error(job, err_msg or "Unknown error")


def start_mono_job(dataset_id: str) -> str:
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    job = _Job(job_id=job_id, mode="mono", dataset_id=dataset_id, thread_count=1, process_count=1)
    with _lock:
        _jobs[job_id] = job
    threading.Thread(target=_run_mono, args=(job_id,), daemon=True).start()
    return job_id


def start_multi_job(dataset_id: str, thread_count: int) -> str:
    if thread_count < 1:
        raise ValueError("thread_count must be >= 1")
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    job = _Job(job_id=job_id, mode="multi", dataset_id=dataset_id, thread_count=thread_count, process_count=1)
    with _lock:
        _jobs[job_id] = job
    threading.Thread(target=_run_multi, args=(job_id,), daemon=True).start()
    return job_id


def start_process_job(dataset_id: str, process_count: int) -> str:
    if process_count < 1:
        raise ValueError("process_count must be >= 1")
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    job = _Job(job_id=job_id, mode="process", dataset_id=dataset_id, thread_count=1, process_count=process_count)
    with _lock:
        _jobs[job_id] = job
    threading.Thread(target=_run_process, args=(job_id,), daemon=True).start()
    return job_id


def get_status(job_id: str) -> JobStatusResponse:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise KeyError(f"Job not found: {job_id}")

        elapsed = job.timing_ms if job.state == "done" else _elapsed_ms(job)

        return JobStatusResponse(
            state=job.state,
            progress_percent=job.progress_percent,
            processed_lines=job.processed_lines,
            total_lines=job.total_lines_estimate,
            processed_files=job.processed_files,
            total_files=job.total_files,
            started_at=job.started_at,
            elapsed_ms=elapsed,
            error_message=job.error_message,
        )


def get_result(job_id: str) -> JobResultResponse:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise KeyError(f"Job not found: {job_id}")
        if job.state != "done" or job.report is None:
            raise RuntimeError(f"Job not done: {job_id}")

        return JobResultResponse(
            timing_ms=job.timing_ms,
            resource_samples=job.resource_samples,
            report=job.report,
        )
