// ===== FILE: ./frontend/src/app/app.ts =====
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  signal,
} from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { timer } from 'rxjs';
import { exhaustMap } from 'rxjs/operators';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from './core/api.service';
import type {
  DatasetCreateRequest,
  DatasetCreateResponse,
  JobResultResponse,
  JobStatusResponse,
  BenchmarkRequest,
  BenchmarkResponse,
  BenchmarkMode,
  BenchmarkStats,
} from './core/api.types';

interface PanelSignals {
  title: string;

  jobId: ReturnType<typeof signal<string | null>>;
  status: ReturnType<typeof signal<JobStatusResponse | null>>;
  result: ReturnType<typeof signal<JobResultResponse | null>>;
  error: ReturnType<typeof signal<string | null>>;

  isPolling: ReturnType<typeof signal<boolean>>;
  stopPolling: () => void;
}

type BenchmarkBar = {
  label: string;
  mean: number;
  std: number;
  x: number;
  y: number;
  w: number;
  h: number;
  errTopY: number;
  errBottomY: number;
};

type BenchmarkRow = {
  threads: number;
  mean: number;
  std: number;
  runs: number[];
};

type DatasetPresetKey = 'small' | 'medium' | 'large';

type DatasetPreset = Readonly<{
  key: DatasetPresetKey;
  label: string;
  files_count: number;
  lines_per_file: number;
  error_rate: number;
  users_count: number;
}>;

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null;
}

@Component({
  selector: 'app-root',
  imports: [ReactiveFormsModule],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  // Faster polling helps multi-thread runs show visible progress before finishing.
  private readonly pollMs = 150;

  // Dataset presets (UI helper)
  readonly datasetPresets: readonly DatasetPreset[] = [
    { key: 'small', label: 'Small', files_count: 8, lines_per_file: 30_000, error_rate: 0.05, users_count: 2_000 },
    { key: 'medium', label: 'Medium', files_count: 16, lines_per_file: 60_000, error_rate: 0.05, users_count: 5_000 },
    { key: 'large', label: 'Large', files_count: 24, lines_per_file: 90_000, error_rate: 0.05, users_count: 10_000 },
  ] as const;

  // --------- Forms (Reactive) ----------
  readonly datasetForm = new FormGroup({
    seed: new FormControl(123, { nonNullable: true, validators: [Validators.required] }),
    files_count: new FormControl(10, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1)],
    }),
    lines_per_file: new FormControl(50_000, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1)],
    }),
    error_rate: new FormControl(0.05, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(1)],
    }),
    users_count: new FormControl(2000, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1)],
    }),
    endpoints_text: new FormControl(['/api/login', '/api/logout', '/api/items', '/api/items/42'].join('\n'), {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });

  readonly runForm = new FormGroup({
    dataset_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    thread_count: new FormControl(4, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
  });

  // Benchmark form (sync call to /api/benchmark)
  readonly benchmarkForm = new FormGroup({
    dataset_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    runs: new FormControl(10, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    mode: new FormControl<BenchmarkMode>('both', { nonNullable: true, validators: [Validators.required] }),
    thread_counts_text: new FormControl('1\n2\n4\n8', { nonNullable: true, validators: [Validators.required] }),
  });

  // --------- State (Signals) ----------
  readonly dataset = signal<DatasetCreateResponse | null>(null);

  // Panels
  readonly mono = this.createPanel('Mono-thread');
  readonly multi = this.createPanel('Multi-thread');

  // Derived chart polylines (signals)
  readonly monoCpuPoints = computed(() => this.toPolylinePoints(this.mono.result(), 'cpu_percent', 0));
  readonly monoMemPoints = computed(() => this.toPolylinePoints(this.mono.result(), 'rss_mb', null));

  readonly multiCpuPoints = computed(() => this.toPolylinePoints(this.multi.result(), 'cpu_percent', 0));
  readonly multiMemPoints = computed(() => this.toPolylinePoints(this.multi.result(), 'rss_mb', null));

  // Benchmark state
  readonly benchmarkRunning = signal(false);
  readonly benchmarkError = signal<string | null>(null);
  readonly benchmarkResult = signal<BenchmarkResponse | null>(null);

  // Benchmark derived
  readonly benchmarkRows = computed<BenchmarkRow[]>(() => {
    const res = this.benchmarkResult();
    if (!res) return [];

    const out: BenchmarkRow[] = [];
    for (const [k, v] of Object.entries(res.multi_by_threads ?? {})) {
      const threads = Number(k);
      const st = v as BenchmarkStats;
      out.push({
        threads,
        mean: st?.mean_ms ?? 0,
        std: st?.std_ms ?? 0,
        runs: st?.runs_ms ?? [],
      });
    }

    out.sort((a, b) => a.threads - b.threads);
    return out;
  });

  readonly benchmarkBars = computed<BenchmarkBar[]>(() => {
    const res = this.benchmarkResult();
    const bar = res?.bar_chart;
    if (!bar || !bar.labels?.length) return [];

    const labels = bar.labels;
    const means = bar.means_ms ?? [];
    const stds = bar.stds_ms ?? [];

    const W = 300;
    const H = 120;

    const padTop = 10;
    const padBottom = 22;
    const padLeft = 10;
    const padRight = 10;

    const chartH = H - padTop - padBottom;
    const chartW = W - padLeft - padRight;

    const maxMean = Math.max(1e-9, ...means);
    const maxStdTop = Math.max(1e-9, ...means.map((m, i) => m + (stds[i] ?? 0)));
    const scaleMax = Math.max(maxMean, maxStdTop);

    const n = labels.length;
    const gap = 16;
    const barW = n > 0 ? Math.max(18, Math.floor((chartW - gap * (n - 1)) / n)) : 24;

    const bars: BenchmarkBar[] = [];

    for (let i = 0; i < n; i++) {
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);

      const x = padLeft + i * (barW + gap);
      const h = Math.max(0, (mean / scaleMax) * chartH);
      const y = padTop + (chartH - h);

      const errTop = mean + std;
      const errBot = Math.max(0, mean - std);

      const errTopY = padTop + (chartH - (errTop / scaleMax) * chartH);
      const errBottomY = padTop + (chartH - (errBot / scaleMax) * chartH);

      bars.push({
        label: String(labels[i]),
        mean,
        std,
        x,
        y,
        w: barW,
        h,
        errTopY,
        errBottomY,
      });
    }

    return bars;
  });

  readonly benchmarkLinePoints = computed(() => {
    const res = this.benchmarkResult();
    const line = res?.line_chart;
    if (!line || !line.thread_counts?.length) return '';

    const W = 300;
    const H = 120;

    const padTop = 10;
    const padBottom = 22;
    const padLeft = 10;
    const padRight = 10;

    const xs = line.thread_counts.map((t) => Number(t));
    const ys = line.means_ms.map((m) => Number(m));

    if (xs.length < 2) return '';

    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);

    const chartW = W - padLeft - padRight;
    const chartH = H - padTop - padBottom;

    const spanX = Math.max(1e-9, maxX - minX);
    const spanY = Math.max(1e-9, maxY - minY);

    const pts = xs.map((xv, i) => {
      const yv = ys[i];
      const x = padLeft + ((xv - minX) / spanX) * chartW;
      const y = padTop + (chartH - ((yv - minY) / spanY) * chartH);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });

    return pts.join(' ');
  });

  readonly benchmarkSpeedupText = computed(() => {
    const res = this.benchmarkResult();
    if (!res || !res.mono || !res.bar_chart?.labels?.length) return null;

    const monoMean = res.mono.mean_ms ?? 0;
    const idxMulti = res.bar_chart.labels.findIndex((l) => String(l).startsWith('multi'));
    if (idxMulti < 0) return null;

    const multiMean = Number(res.bar_chart.means_ms[idxMulti] ?? 0);
    if (monoMean <= 0 || multiMean <= 0) return null;

    const speedup = monoMean / multiMean;
    return `${speedup.toFixed(2)}x`;
  });

  constructor() {
    effect(() => {
      const jobId = this.mono.jobId();
      this.bindPolling(this.mono, jobId);
    });

    effect(() => {
      const jobId = this.multi.jobId();
      this.bindPolling(this.multi, jobId);
    });
  }

  // ---------- Dataset presets ----------
  applyPreset(key: DatasetPresetKey): void {
    const p = this.datasetPresets.find((x) => x.key === key);
    if (!p) return;

    this.datasetForm.patchValue({
      files_count: p.files_count,
      lines_per_file: p.lines_per_file,
      error_rate: p.error_rate,
      users_count: p.users_count,
    });
  }

  // ---------- Actions ----------
  generateDataset(): void {
    if (this.datasetForm.invalid) {
      this.datasetForm.markAllAsTouched();
      return;
    }

    const v = this.datasetForm.getRawValue();
    const payload: DatasetCreateRequest = {
      seed: v.seed,
      files_count: v.files_count,
      lines_per_file: v.lines_per_file,
      error_rate: v.error_rate,
      users_count: v.users_count,
      endpoints_pool: this.parseEndpoints(v.endpoints_text),
    };

    this.api.createDataset(payload).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.dataset.set(res);
        this.runForm.controls.dataset_id.setValue(res.dataset_id);
        this.benchmarkForm.controls.dataset_id.setValue(res.dataset_id);
      },
      error: (err) => alert(this.httpErrorToText(err)),
    });
  }

  startMono(): void {
    if (this.runForm.controls.dataset_id.invalid) {
      this.runForm.controls.dataset_id.markAsTouched();
      return;
    }
    const datasetId = this.runForm.controls.dataset_id.getRawValue().trim();

    this.resetPanel(this.mono);
    this.api
      .startMono({ dataset_id: datasetId })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => this.mono.jobId.set(res.job_id),
        error: (err) => this.mono.error.set(this.httpErrorToText(err)),
      });
  }

  startMulti(): void {
    if (this.runForm.invalid) {
      this.runForm.markAllAsTouched();
      return;
    }
    const datasetId = this.runForm.controls.dataset_id.getRawValue().trim();
    const threadCount = this.runForm.controls.thread_count.getRawValue();

    this.resetPanel(this.multi);
    this.api
      .startMulti({ dataset_id: datasetId, thread_count: threadCount })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => this.multi.jobId.set(res.job_id),
        error: (err) => this.multi.error.set(this.httpErrorToText(err)),
      });
  }

  runBenchmark(): void {
    if (this.benchmarkForm.invalid) {
      this.benchmarkForm.markAllAsTouched();
      return;
    }

    const v = this.benchmarkForm.getRawValue();
    const datasetId = v.dataset_id.trim();
    const runs = Number(v.runs);
    const mode = v.mode;

    const threadCounts = this.parseThreadCounts(v.thread_counts_text);
    const req: BenchmarkRequest = {
      dataset_id: datasetId,
      runs,
      mode,
      thread_counts: threadCounts,
    };

    this.benchmarkError.set(null);
    this.benchmarkResult.set(null);
    this.benchmarkRunning.set(true);

    this.api.runBenchmark(req).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.benchmarkResult.set(res);
        this.benchmarkRunning.set(false);
      },
      error: (err) => {
        this.benchmarkError.set(this.httpErrorToText(err));
        this.benchmarkRunning.set(false);
      },
    });
  }

  stop(panel: PanelSignals): void {
    panel.stopPolling();
  }

  // ---------- Polling ----------
  private bindPolling(panel: PanelSignals, jobId: string | null): void {
    panel.stopPolling();
    if (!jobId) return;

    panel.isPolling.set(true);

    // exhaustMap prevents canceling in-flight HTTP calls (no "canceled" spam)
    const sub = timer(0, this.pollMs)
      .pipe(takeUntilDestroyed(this.destroyRef), exhaustMap(() => this.api.getJobStatus(jobId)))
      .subscribe({
        next: (st) => {
          panel.status.set(st);

          if (st.state === 'error') {
            panel.error.set(st.error_message ?? 'Job failed');
            panel.isPolling.set(false);
            sub.unsubscribe();
            return;
          }

          if (st.state === 'done') {
            panel.isPolling.set(false);
            sub.unsubscribe();

            this.api.getJobResult(jobId).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
              next: (res) => panel.result.set(res),
              error: (err) => panel.error.set(this.httpErrorToText(err)),
            });
          }
        },
        error: (err) => {
          panel.error.set(this.httpErrorToText(err));
          panel.isPolling.set(false);
          sub.unsubscribe();
        },
      });

    panel.stopPolling = () => {
      if (!sub.closed) sub.unsubscribe();
      panel.isPolling.set(false);
    };
  }

  // ---------- Helpers ----------
  private createPanel(title: string): PanelSignals {
    const jobId = signal<string | null>(null);
    const status = signal<JobStatusResponse | null>(null);
    const result = signal<JobResultResponse | null>(null);
    const error = signal<string | null>(null);
    const isPolling = signal<boolean>(false);

    return {
      title,
      jobId,
      status,
      result,
      error,
      isPolling,
      stopPolling: () => {
        isPolling.set(false);
      },
    };
  }

  private resetPanel(panel: PanelSignals): void {
    panel.stopPolling();
    panel.jobId.set(null);
    panel.status.set(null);
    panel.result.set(null);
    panel.error.set(null);
    panel.isPolling.set(false);
  }

  private parseEndpoints(text: string): string[] {
    const lines = text
      .split('\n')
      .map((s) => s.trim())
      .filter((s) => s.length > 0);

    return lines.length ? lines : ['/'];
  }

  private parseThreadCounts(text: string): number[] {
    const raw = text
      .split(/[\s,]+/g)
      .map((s) => s.trim())
      .filter(Boolean);

    const nums = raw
      .map((s) => Number(s))
      .filter((n) => Number.isFinite(n) && n >= 1)
      .map((n) => Math.floor(n));

    const unique = Array.from(new Set(nums));
    unique.sort((a, b) => a - b);
    return unique.length ? unique : [1, 2, 4, 8];
  }

  private httpErrorToText(err: unknown): string {
    if (!isRecord(err)) return 'Request failed';

    const errorObj = err['error'];
    if (isRecord(errorObj)) {
      const detail = errorObj['detail'];
      if (typeof detail === 'string' && detail.trim().length) return detail;
    }

    const msg = err['message'];
    if (typeof msg === 'string' && msg.trim().length) return msg;

    return 'Request failed';
  }

  private toPolylinePoints(
    result: JobResultResponse | null,
    key: 'cpu_percent' | 'rss_mb',
    minOverride: number | null
  ): string {
    const samples = result?.resource_samples ?? [];
    if (samples.length < 2) return '';

    const W = 300;
    const H = 120;

    const maxT = Math.max(...samples.map((s) => s.t_ms));
    const values = samples.map((s) => (key === 'cpu_percent' ? s.cpu_percent : s.rss_mb));

    const minV = minOverride !== null ? minOverride : Math.min(...values);
    const maxV = Math.max(...values);
    const spanV = Math.max(1e-9, maxV - minV);

    return samples
      .map((s) => {
        const x = (s.t_ms / maxT) * W;
        const v = key === 'cpu_percent' ? s.cpu_percent : s.rss_mb;
        const y = H - ((v - minV) / spanV) * H;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }
}
