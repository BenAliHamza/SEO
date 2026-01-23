from fastapi import APIRouter, HTTPException

from backend.app.models.schemas import (
    AnalyzeMonoRequest,
    AnalyzeMultiRequest,
    AnalyzeProcessRequest,
    BenchmarkRequest,
    BenchmarkResponse,
    DatasetCreateRequest,
    DatasetCreateResponse,
    DeadlockDemoRequest,
    DeadlockDemoResponse,
    IOTaskMonoRequest,
    IOTaskResponse,
    IOTaskThreadsRequest,
    JobResultResponse,
    JobStartResponse,
    JobStatusResponse,
    OverheadDemoRequest,
    OverheadDemoResponse,
    RaceDemoRequest,
    RaceDemoResponse,
)
from backend.app.services.benchmark import run_benchmark
from backend.app.services.deadlock_demo import run_deadlock_demo
from backend.app.services.io_task import run_io_mono, run_io_threads
from backend.app.services.job_manager import (
    get_result,
    get_status,
    start_mono_job,
    start_multi_job,
    start_process_job,
)
from backend.app.services.log_generator import generate_dataset
from backend.app.services.overhead_demo import run_overhead_demo
from backend.app.services.race_demo import run_race_demo

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok"}


@router.post("/datasets", response_model=DatasetCreateResponse)
def create_dataset(req: DatasetCreateRequest) -> DatasetCreateResponse:
    return generate_dataset(req)


@router.post("/analyze/mono", response_model=JobStartResponse)
def analyze_mono(req: AnalyzeMonoRequest) -> JobStartResponse:
    try:
        job_id = start_mono_job(req.dataset_id)
        return JobStartResponse(job_id=job_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/analyze/multi", response_model=JobStartResponse)
def analyze_multi(req: AnalyzeMultiRequest) -> JobStartResponse:
    try:
        job_id = start_multi_job(req.dataset_id, req.thread_count)
        return JobStartResponse(job_id=job_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/analyze/process", response_model=JobStartResponse)
def analyze_process(req: AnalyzeProcessRequest) -> JobStartResponse:
    try:
        job_id = start_process_job(req.dataset_id, req.process_count)
        return JobStartResponse(job_id=job_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/jobs/{job_id}/status", response_model=JobStatusResponse)
def job_status(job_id: str) -> JobStatusResponse:
    try:
        return get_status(job_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/jobs/{job_id}/result", response_model=JobResultResponse)
def job_result(job_id: str) -> JobResultResponse:
    try:
        return get_result(job_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/benchmark", response_model=BenchmarkResponse)
def benchmark(req: BenchmarkRequest) -> BenchmarkResponse:
    try:
        return run_benchmark(req)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/race-demo", response_model=RaceDemoResponse)
def race_demo(req: RaceDemoRequest) -> RaceDemoResponse:
    try:
        return run_race_demo(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/deadlock-demo", response_model=DeadlockDemoResponse)
def deadlock_demo(req: DeadlockDemoRequest) -> DeadlockDemoResponse:
    try:
        return run_deadlock_demo(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/io/mono", response_model=IOTaskResponse)
def io_mono(req: IOTaskMonoRequest) -> IOTaskResponse:
    try:
        return run_io_mono(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/io/threads", response_model=IOTaskResponse)
def io_threads(req: IOTaskThreadsRequest) -> IOTaskResponse:
    try:
        return run_io_threads(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/overhead-demo", response_model=OverheadDemoResponse)
def overhead_demo(req: OverheadDemoRequest) -> OverheadDemoResponse:
    try:
        return run_overhead_demo(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
