# Backend API Contract

Base

Base URL: http://localhost:8000

All responses are JSON.

Dataset (synthetic logs)

POST /api/datasets

Request fields: seed, files_count, lines_per_file, error_rate, endpoints_pool, users_count

Response fields: dataset_id, files_count, lines_per_file, total_lines, path

Start analysis jobs

POST /api/analyze/mono

Request: dataset_id

Response: job_id

POST /api/analyze/multi

Request: dataset_id, thread_count

Response: job_id

Job progress (responsiveness)

GET /api/jobs/{job_id}/status

Response fields:

state (queued|running|done|error)

progress_percent (0..100)

processed_lines

total_lines_estimate

started_at

elapsed_ms

Job results (timing + resources + report)

GET /api/jobs/{job_id}/result

Response fields:

timing_ms (analysis time measured server-side)

resource_samples (list of samples with: t_ms, cpu_percent, rss_mb)

report (the analyzer outputs from docs/spec.md)

Benchmark (10 runs + mean/std dev + scalability)

POST /api/benchmark

Request: dataset_id, runs (default 10), thread_counts (list), mode (mono|multi|both)

Response fields:

raw times per configuration

mean_ms, std_ms

ready-to-plot arrays for:

bar chart (mono vs multi mean/std)

line chart (threads vs mean/std)