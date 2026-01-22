from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict

# -----------------------------
# Dataset (synthetic logs)
# -----------------------------
class DatasetCreateRequest(BaseModel):
    seed: int = Field(..., description="Random seed for reproducible generation")
    files_count: int = Field(..., ge=1)
    lines_per_file: int = Field(..., ge=1)
    error_rate: float = Field(..., ge=0.0, le=1.0)
    endpoints_pool: List[str] = Field(..., min_length=1)
    users_count: int = Field(..., ge=1)


class DatasetCreateResponse(BaseModel):
    dataset_id: str
    files_count: int
    lines_per_file: int
    total_lines: int
    path: str


# -----------------------------
# Analysis job start requests
# -----------------------------
class AnalyzeMonoRequest(BaseModel):
    dataset_id: str


class AnalyzeMultiRequest(BaseModel):
    dataset_id: str
    thread_count: int = Field(..., ge=1)


class AnalyzeProcessRequest(BaseModel):
    dataset_id: str
    process_count: int = Field(..., ge=1)


class JobStartResponse(BaseModel):
    job_id: str


# -----------------------------
# Job status / progress
# -----------------------------
JobState = Literal["queued", "running", "done", "error"]


class JobStatusResponse(BaseModel):
    """
    Frontend expects:
      - processed_lines
      - total_lines
    We also expose processed_files/total_files for better UI and demo clarity.
    """
    state: JobState
    progress_percent: float = Field(..., ge=0.0, le=100.0)

    processed_lines: int = Field(..., ge=0)
    total_lines: int = Field(..., ge=0)

    processed_files: int = Field(default=0, ge=0)
    total_files: int = Field(default=0, ge=0)

    started_at: Optional[str] = Field(
        default=None,
        description="ISO8601 timestamp string (server time) when job started",
    )
    elapsed_ms: int = Field(..., ge=0)
    error_message: Optional[str] = None


# -----------------------------
# Analysis outputs
# -----------------------------
class NamedCount(BaseModel):
    name: str
    count: int = Field(..., ge=0)


class AnalyzerReport(BaseModel):
    total_lines: int = Field(..., ge=0)
    total_errors: int = Field(..., ge=0)
    error_rate: float = Field(..., ge=0.0, le=1.0)

    top_5_endpoints_by_count: List[NamedCount] = Field(default_factory=list)
    top_5_users_by_count: List[NamedCount] = Field(default_factory=list)

    latency_min_ms: int = Field(..., ge=0)
    latency_avg_ms: float = Field(..., ge=0.0)
    latency_p95_ms: float = Field(..., ge=0.0)


class ResourceSample(BaseModel):
    t_ms: int = Field(..., ge=0, description="Time since job start (ms)")
    cpu_percent: float = Field(..., ge=0.0, description="Process CPU % at sample time")
    rss_mb: float = Field(..., ge=0.0, description="Resident memory (MB) at sample time")


class JobResultResponse(BaseModel):
    timing_ms: int = Field(..., ge=0, description="Server-side analysis time (ms)")
    resource_samples: List[ResourceSample] = Field(default_factory=list)
    report: AnalyzerReport


# -----------------------------
# Benchmarking (10 runs, mean/std, scalability)
# -----------------------------
BenchmarkMode = Literal["mono", "multi", "process", "both", "all"]


class BenchmarkRequest(BaseModel):
    dataset_id: str
    runs: int = Field(default=10, ge=1)
    thread_counts: List[int] = Field(default_factory=lambda: [1, 2, 4, 8])
    process_counts: List[int] = Field(default_factory=lambda: [1, 2, 4, 8])
    mode: BenchmarkMode = "both"


class BenchmarkStats(BaseModel):
    mean_ms: float = Field(..., ge=0.0)
    std_ms: float = Field(..., ge=0.0)
    runs_ms: List[float] = Field(default_factory=list)


class BarChartData(BaseModel):
    labels: List[str] = Field(default_factory=list)
    means_ms: List[float] = Field(default_factory=list)
    stds_ms: List[float] = Field(default_factory=list)


class LineChartData(BaseModel):
    thread_counts: List[int] = Field(default_factory=list)
    means_ms: List[float] = Field(default_factory=list)
    stds_ms: List[float] = Field(default_factory=list)


class BenchmarkResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: BenchmarkMode
    mono: Optional[BenchmarkStats] = None

    multi_by_threads: Dict[int, BenchmarkStats] = Field(default_factory=dict)
    process_by_workers: Dict[int, BenchmarkStats] = Field(default_factory=dict)

    bar_chart: BarChartData = Field(default_factory=BarChartData)
    line_chart: LineChartData = Field(default_factory=LineChartData)
    process_line_chart: LineChartData = Field(default_factory=LineChartData)


# -----------------------------
# Race condition demo (buggy vs fixed)
# -----------------------------
class RaceDemoRequest(BaseModel):
    thread_count: int = Field(..., ge=1)
    iterations: int = Field(..., ge=1)
    yield_every: int = Field(default=1024, ge=0)


class RaceDemoCaseResult(BaseModel):
    value: int
    timing_ms: int = Field(..., ge=0)


class RaceDemoResponse(BaseModel):
    thread_count: int
    iterations: int
    yield_every: int
    expected: int
    buggy: RaceDemoCaseResult
    fixed: RaceDemoCaseResult
