//===== FILE: ./frontend/src/app/core/api.service.ts =====
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../environments/environment';
import {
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
} from './api.types';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly baseUrl = environment.apiBaseUrl;

  constructor(private readonly http: HttpClient) {}

  createDataset(payload: DatasetCreateRequest): Observable<DatasetCreateResponse> {
    return this.http.post<DatasetCreateResponse>(`${this.baseUrl}/api/datasets`, payload);
  }

  startMono(payload: AnalyzeMonoRequest): Observable<JobStartResponse> {
    return this.http.post<JobStartResponse>(`${this.baseUrl}/api/analyze/mono`, payload);
  }

  startMulti(payload: AnalyzeMultiRequest): Observable<JobStartResponse> {
    return this.http.post<JobStartResponse>(`${this.baseUrl}/api/analyze/multi`, payload);
  }

  startProcess(payload: AnalyzeProcessRequest): Observable<JobStartResponse> {
    return this.http.post<JobStartResponse>(`${this.baseUrl}/api/analyze/process`, payload);
  }

  getJobStatus(jobId: string): Observable<JobStatusResponse> {
    return this.http.get<JobStatusResponse>(`${this.baseUrl}/api/jobs/${jobId}/status`);
  }

  getJobResult(jobId: string): Observable<JobResultResponse> {
    return this.http.get<JobResultResponse>(`${this.baseUrl}/api/jobs/${jobId}/result`);
  }

  runBenchmark(req: BenchmarkRequest): Observable<BenchmarkResponse> {
    return this.http.post<BenchmarkResponse>(`${this.baseUrl}/api/benchmark`, req);
  }

  runRaceDemo(req: RaceDemoRequest): Observable<RaceDemoResponse> {
    return this.http.post<RaceDemoResponse>(`${this.baseUrl}/api/race-demo`, req);
  }

  runDeadlockDemo(req: DeadlockDemoRequest): Observable<DeadlockDemoResponse> {
    return this.http.post<DeadlockDemoResponse>(`${this.baseUrl}/api/deadlock-demo`, req);
  }

  runIOMono(req: IOTaskMonoRequest): Observable<IOTaskResponse> {
    return this.http.post<IOTaskResponse>(`${this.baseUrl}/api/io/mono`, req);
  }

  runIOThreads(req: IOTaskThreadsRequest): Observable<IOTaskResponse> {
    return this.http.post<IOTaskResponse>(`${this.baseUrl}/api/io/threads`, req);
  }

  runOverheadDemo(req: OverheadDemoRequest): Observable<OverheadDemoResponse> {
    return this.http.post<OverheadDemoResponse>(`${this.baseUrl}/api/overhead-demo`, req);
  }
}
