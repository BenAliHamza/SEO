# Spec — Synthetic Logs + Analyzer (Mono vs Multi)

## Goal
Compare a mono-thread analyzer vs a multi-thread analyzer on the SAME dataset.

## Synthetic log format (1 line = 1 event)
Text format (one event per line), fields separated by "|":

timestamp_iso|level|endpoint|latency_ms|user_id

- timestamp_iso: ISO8601 (example: 2026-01-21T10:15:30.123Z)
- level: INFO | WARN | ERROR
- endpoint: string (example: /api/login)
- latency_ms: integer >= 0
- user_id: integer >= 1

Example line:
2026-01-21T10:15:30.123Z|INFO|/api/login|84|17

## Generator configuration (must be controllable from frontend)
- seed (int): for reproducible generation
- files_count (int)
- lines_per_file (int)
- error_rate (0..1): probability a line is ERROR
- endpoints_pool (list of strings)
- users_count (int)

Output:
- logs written under: data/<dataset_id>/file_001.log ... file_N.log

## Analyzer outputs (report)
For a given dataset:
- total_lines
- total_errors
- error_rate = total_errors / total_lines
- top_5_endpoints_by_count
- top_5_users_by_count
- latency_min_ms
- latency_avg_ms
- latency_p95_ms

## Correctness rule
Mono and Multi MUST produce identical reports for the same dataset.

## Benchmark rules (exam requirement)
- Execution time is measured server-side for the analysis phase (not HTTP/UI time)
- 10 runs per configuration
- compute mean + standard deviation
- scalability test: vary thread_count (e.g., 1, 2, 4, 8)

## Responsiveness requirement
While analysis runs, progress must be visible (percent + loader).

## Resource metrics requirement
During analysis, sample CPU% and memory usage over time and return them for visualization.
