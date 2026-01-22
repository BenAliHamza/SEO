export type JobState = 'queued' | 'running' | 'done' | 'error';

export interface DatasetCreateRequest {
  seed: number;
  files_count: number;
  lines_per_file: number;
  error_rate: number; // 0..1
  endpoints_pool: string[];
  users_count: number;
}

export interface DatasetCreateResponse {
  dataset_id: string;
  files_count: number;
  lines_per_file: number;
  total_lines: number;
  path: string;
}

export interface AnalyzeMonoRequest {
  dataset_id: string;
}

export interface AnalyzeMultiRequest {
  dataset_id: string;
  thread_count: number;
}

/**
 * Multi-process analysis.
 * Assumption (based on our backend change): POST /api/analyze/process
 * payload: { dataset_id, process_count }
 */
export interface AnalyzeProcessRequest {
  dataset_id: string;
  process_count: number;
}

export interface JobStartResponse {
  job_id: string;
}

export interface JobStatusResponse {
  state: JobState;
  progress_percent: number; // 0..100

  processed_lines: number;
  // matches backend: total_lines_estimate
  total_lines: number;

  processed_files: number;
  total_files: number;

  started_at: string | null;
  elapsed_ms: number;
  error_message: string | null;
}

export interface NamedCount {
  name: string;
  count: number;
}

export interface AnalyzerReport {
  total_lines: number;
  total_errors: number;
  error_rate: number;

  top_5_endpoints_by_count: NamedCount[];
  top_5_users_by_count: NamedCount[];

  latency_min_ms: number;
  latency_avg_ms: number;
  latency_p95_ms: number;
}

export interface ResourceSample {
  t_ms: number;
  cpu_percent: number;
  rss_mb: number;
}

export interface JobResultResponse {
  timing_ms: number;
  resource_samples: ResourceSample[];
  report: AnalyzerReport;
}

export type BenchmarkMode = 'mono' | 'multi' | 'both';

export interface BenchmarkRequest {
  dataset_id: string;
  runs?: number;
  thread_counts: number[];
  mode: BenchmarkMode;
}

export interface BenchmarkStats {
  mean_ms: number;
  std_ms: number;
  runs_ms: number[];
}

export interface BarChartData {
  labels: string[];
  means_ms: number[];
  stds_ms: number[];
}

export interface LineChartData {
  thread_counts: number[];
  means_ms: number[];
  stds_ms: number[];
}

export interface BenchmarkResponse {
  mode: BenchmarkMode;
  mono?: BenchmarkStats | null;
  // backend returns JSON object keys as strings ("1","2","4"...)
  multi_by_threads: Record<string, BenchmarkStats>;
  bar_chart: BarChartData;
  line_chart: LineChartData;
}
