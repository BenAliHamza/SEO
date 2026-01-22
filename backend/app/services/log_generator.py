# ===== FILE: ./backend/app/services/log_generator.py =====
from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

from backend.app.core.config import DATA_DIR
from backend.app.models.schemas import DatasetCreateRequest, DatasetCreateResponse


def _iso_ts(dt: datetime) -> str:
    # ISO8601 with milliseconds and 'Z'
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _safe_endpoints(endpoints: List[str]) -> List[str]:
    cleaned = [e.strip() for e in endpoints if e and e.strip()]
    if not cleaned:
        cleaned = ["/"]
    return cleaned


def generate_dataset(req: DatasetCreateRequest) -> DatasetCreateResponse:
    """
    Generate synthetic log files under: data/<dataset_id>/file_XXX.log

    Format per line:
      timestamp_iso|level|endpoint|latency_ms|user_id

    Also writes:
      data/<dataset_id>/meta.json
      (used by the backend to show accurate progress in jobs)
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    dataset_id = f"ds_{uuid.uuid4().hex[:12]}"
    dataset_dir: Path = DATA_DIR / dataset_id
    dataset_dir.mkdir(parents=True, exist_ok=False)

    rng = random.Random(req.seed)
    endpoints = _safe_endpoints(req.endpoints_pool)

    # Deterministic base timestamp for reproducibility across machines
    base_time = datetime(2026, 1, 21, 0, 0, 0, tzinfo=timezone.utc)

    total_lines = req.files_count * req.lines_per_file

    # Write meta.json (video-friendly progress accuracy)
    meta_path = dataset_dir / "meta.json"
    meta_payload = {
        "dataset_id": dataset_id,
        "files_count": req.files_count,
        "lines_per_file": req.lines_per_file,
        "total_lines": total_lines,
        "seed": req.seed,
        "error_rate": req.error_rate,
        "users_count": req.users_count,
        "endpoints_pool": endpoints,
        "format": "timestamp_iso|level|endpoint|latency_ms|user_id",
    }
    meta_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")

    for i in range(1, req.files_count + 1):
        file_path = dataset_dir / f"file_{i:03d}.log"
        with file_path.open("w", encoding="utf-8") as f:
            for _ in range(req.lines_per_file):
                # Timestamp increments by 1..20 ms
                base_time = base_time + timedelta(milliseconds=rng.randint(1, 20))

                # Level distribution
                if rng.random() < req.error_rate:
                    level = "ERROR"
                else:
                    level = "WARN" if rng.random() < 0.10 else "INFO"

                endpoint = rng.choice(endpoints)

                # Latency: mixture with a tail
                if rng.random() < 0.90:
                    latency_ms = rng.randint(10, 200)
                else:
                    latency_ms = rng.randint(200, 1200)

                user_id = rng.randint(1, req.users_count)

                f.write(f"{_iso_ts(base_time)}|{level}|{endpoint}|{latency_ms}|{user_id}\n")

    return DatasetCreateResponse(
        dataset_id=dataset_id,
        files_count=req.files_count,
        lines_per_file=req.lines_per_file,
        total_lines=total_lines,
        path=f"data/{dataset_id}",
    )
