from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, Tuple

from backend.app.models.schemas import AnalyzerReport, NamedCount


@dataclass(frozen=True)
class LogRecord:
    timestamp_iso: str
    level: str
    endpoint: str
    latency_ms: int
    user_id: int


def parse_log_line(line: str) -> LogRecord:
    """
    Parse one log line with format:
      timestamp_iso|level|endpoint|latency_ms|user_id
    Raises ValueError if the line is invalid.
    """
    raw = line.strip()
    if not raw:
        raise ValueError("Empty log line")

    parts = raw.split("|")
    if len(parts) != 5:
        raise ValueError(f"Invalid field count: expected 5, got {len(parts)}")

    ts, level, endpoint, latency_s, user_s = parts

    level = level.strip()
    if level not in {"INFO", "WARN", "ERROR"}:
        raise ValueError(f"Invalid level: {level!r}")

    endpoint = endpoint.strip()
    if not endpoint:
        raise ValueError("Empty endpoint")

    try:
        latency_ms = int(latency_s)
    except ValueError as e:
        raise ValueError(f"Invalid latency_ms: {latency_s!r}") from e
    if latency_ms < 0:
        raise ValueError(f"Negative latency_ms: {latency_ms}")

    try:
        user_id = int(user_s)
    except ValueError as e:
        raise ValueError(f"Invalid user_id: {user_s!r}") from e
    if user_id < 1:
        raise ValueError(f"Invalid user_id (<1): {user_id}")

    return LogRecord(
        timestamp_iso=ts,
        level=level,
        endpoint=endpoint,
        latency_ms=latency_ms,
        user_id=user_id,
    )


def _p95_from_hist(latency_hist: Dict[int, int], total_latency_count: int) -> float:
    """
    Compute p95 using a discrete histogram of integer latencies.
    Rank-based definition: smallest value v such that CDF(v) >= ceil(0.95 * N).
    """
    if total_latency_count <= 0:
        return 0.0

    target_rank = int(math.ceil(0.95 * total_latency_count))
    cumulative = 0
    for latency in sorted(latency_hist.keys()):
        cumulative += latency_hist[latency]
        if cumulative >= target_rank:
            return float(latency)

    # Fallback (shouldn't happen if hist/count consistent)
    return float(max(latency_hist.keys())) if latency_hist else 0.0


@dataclass
class StatsAccumulator:
    total_lines: int = 0
    total_errors: int = 0

    endpoint_counts: Counter[str] = field(default_factory=Counter)
    user_counts: Counter[int] = field(default_factory=Counter)

    latency_count: int = 0
    latency_sum: int = 0
    latency_min: int = 0
    latency_hist: Dict[int, int] = field(default_factory=dict)

    def add_record(self, rec: LogRecord) -> None:
        self.total_lines += 1

        if rec.level == "ERROR":
            self.total_errors += 1

        self.endpoint_counts[rec.endpoint] += 1
        self.user_counts[rec.user_id] += 1

        self.latency_count += 1
        self.latency_sum += rec.latency_ms

        if self.latency_count == 1:
            self.latency_min = rec.latency_ms
        else:
            self.latency_min = min(self.latency_min, rec.latency_ms)

        self.latency_hist[rec.latency_ms] = self.latency_hist.get(rec.latency_ms, 0) + 1

    def merge(self, other: StatsAccumulator) -> None:
        """
        Merge 'other' into self (used for multi-thread local-stats + final merge).
        """
        self.total_lines += other.total_lines
        self.total_errors += other.total_errors

        self.endpoint_counts.update(other.endpoint_counts)
        self.user_counts.update(other.user_counts)

        if other.latency_count > 0:
            if self.latency_count == 0:
                self.latency_min = other.latency_min
            else:
                self.latency_min = min(self.latency_min, other.latency_min)

        self.latency_count += other.latency_count
        self.latency_sum += other.latency_sum

        for latency, cnt in other.latency_hist.items():
            self.latency_hist[latency] = self.latency_hist.get(latency, 0) + cnt

    def to_report(self) -> AnalyzerReport:
        if self.total_lines <= 0:
            return AnalyzerReport(
                total_lines=0,
                total_errors=0,
                error_rate=0.0,
                top_5_endpoints_by_count=[],
                top_5_users_by_count=[],
                latency_min_ms=0,
                latency_avg_ms=0.0,
                latency_p95_ms=0.0,
            )

        error_rate = self.total_errors / self.total_lines

        top_endpoints = [
            NamedCount(name=name, count=count)
            for name, count in self.endpoint_counts.most_common(5)
        ]

        top_users = [
            NamedCount(name=str(uid), count=count)
            for uid, count in self.user_counts.most_common(5)
        ]

        latency_avg = (self.latency_sum / self.latency_count) if self.latency_count > 0 else 0.0
        latency_p95 = _p95_from_hist(self.latency_hist, self.latency_count)

        return AnalyzerReport(
            total_lines=self.total_lines,
            total_errors=self.total_errors,
            error_rate=float(error_rate),
            top_5_endpoints_by_count=top_endpoints,
            top_5_users_by_count=top_users,
            latency_min_ms=int(self.latency_min) if self.latency_count > 0 else 0,
            latency_avg_ms=float(latency_avg),
            latency_p95_ms=float(latency_p95),
        )


def analyze_lines(lines: Iterable[str]) -> StatsAccumulator:
    """
    Convenience helper: analyze an iterable of lines into a StatsAccumulator.
    """
    acc = StatsAccumulator()
    for line in lines:
        acc.add_record(parse_log_line(line))
    return acc
