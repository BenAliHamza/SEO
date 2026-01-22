//===== FILE: ./frontend/src/app/features/benchmark/benchmark.component.ts =====
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  input,
  signal,
} from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { BenchmarkMode, BenchmarkRequest, BenchmarkResponse, BenchmarkStats } from '../../core/api.types';

type MultiRow = {
  threadCount: number;
  stats: BenchmarkStats;
  speedup: number | null; // mono_mean / multi_mean
  efficiency: number | null; // speedup / threads
};

type ProcRow = {
  processCount: number;
  stats: BenchmarkStats;
  speedup: number | null; // mono_mean / process_mean
  efficiency: number | null; // speedup / processes
};

type SvgTick = { y: number; value: number };

type BarItem = {
  label: string;
  mean: number;
  std: number;
  x: number;
  y: number;
  w: number;
  h: number;
  errY1: number;
  errY2: number;
};

type LineItem = {
  workerCount: number;
  mean: number;
  std: number;
  x: number;
  y: number;
  errY1: number;
  errY2: number;
};

@Component({
  selector: 'app-benchmark',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './benchmark.component.html',
  styleUrl: './benchmark.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BenchmarkComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly datasetId = input<string | null>(null);

  readonly form = new FormGroup({
    dataset_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    runs: new FormControl(10, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    mode: new FormControl<BenchmarkMode>('all', { nonNullable: true, validators: [Validators.required] }),
    thread_counts_text: new FormControl('1,2,4,8', { nonNullable: true, validators: [Validators.required] }),
    process_counts_text: new FormControl('1,2,4,8', { nonNullable: true, validators: [Validators.required] }),
  });

  readonly isRunning = signal(false);
  readonly error = signal<string | null>(null);
  readonly result = signal<BenchmarkResponse | null>(null);

  // ---- Derived data ----
  readonly monoMean = computed(() => this.result()?.mono?.mean_ms ?? null);

  readonly multiRows = computed<MultiRow[]>(() => {
    const res = this.result();
    if (!res) return [];

    const monoMean = res.mono?.mean_ms ?? null;

    const entries = Object.entries(res.multi_by_threads ?? {});
    const baseRows = entries
      .map(([k, stats]) => ({ threadCount: Number(k), stats }))
      .filter((r) => Number.isFinite(r.threadCount))
      .sort((a, b) => a.threadCount - b.threadCount);

    return baseRows.map((r) => {
      const m = r.stats.mean_ms;
      const speedup = monoMean !== null && m > 0 ? monoMean / m : null;
      const efficiency = speedup !== null && r.threadCount > 0 ? speedup / r.threadCount : null;
      return { ...r, speedup, efficiency };
    });
  });

  readonly processRows = computed<ProcRow[]>(() => {
    const res = this.result();
    if (!res) return [];

    const monoMean = res.mono?.mean_ms ?? null;

    const entries = Object.entries(res.process_by_workers ?? {});
    const baseRows = entries
      .map(([k, stats]) => ({ processCount: Number(k), stats }))
      .filter((r) => Number.isFinite(r.processCount))
      .sort((a, b) => a.processCount - b.processCount);

    return baseRows.map((r) => {
      const m = r.stats.mean_ms;
      const speedup = monoMean !== null && m > 0 ? monoMean / m : null;
      const efficiency = speedup !== null && r.processCount > 0 ? speedup / r.processCount : null;
      return { ...r, speedup, efficiency };
    });
  });

  readonly bestMulti = computed(() => {
    const rows = this.multiRows();
    if (!rows.length) return null;
    return rows[rows.length - 1];
  });

  readonly bestProcess = computed(() => {
    const rows = this.processRows();
    if (!rows.length) return null;
    return rows[rows.length - 1];
  });

  readonly speedupBestThreads = computed(() => this.bestMulti()?.speedup ?? null);
  readonly efficiencyBestThreads = computed(() => this.bestMulti()?.efficiency ?? null);

  readonly speedupBestProcess = computed(() => this.bestProcess()?.speedup ?? null);
  readonly efficiencyBestProcess = computed(() => this.bestProcess()?.efficiency ?? null);

  // ---- Chart sizing ----
  readonly BAR_W = 520;
  readonly BAR_H = 220;

  readonly LINE_W = 520;
  readonly LINE_H = 220;

  // ---- Bar chart (backend-provided labels/means/stds) ----
  readonly barMax = computed(() => {
    const res = this.result();
    if (!res) return 1;

    const labels = res.bar_chart?.labels ?? [];
    const means = res.bar_chart?.means_ms ?? [];
    const stds = res.bar_chart?.stds_ms ?? [];

    let mx = 1;
    for (let i = 0; i < labels.length; i++) {
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);
      mx = Math.max(mx, mean + std);
    }
    return mx;
  });

  readonly barTicks = computed<SvgTick[]>(() => {
    const H = this.BAR_H;

    const padT = 16;
    const padB = 44;

    const plotH = H - padT - padB;
    const maxV = this.barMax();

    const ticks: SvgTick[] = [];
    const steps = 4;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const value = maxV * t;
      const y = padT + (1 - t) * plotH;
      ticks.push({ y, value });
    }
    return ticks;
  });

  readonly barItems = computed<BarItem[]>(() => {
    const res = this.result();
    if (!res) return [];

    const labels = res.bar_chart?.labels ?? [];
    const means = res.bar_chart?.means_ms ?? [];
    const stds = res.bar_chart?.stds_ms ?? [];

    const W = this.BAR_W;
    const H = this.BAR_H;

    const padL = 44;
    const padR = 16;
    const padT = 16;
    const padB = 44;

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const maxV = this.barMax();
    const n = Math.max(1, labels.length);
    const gap = 16;
    const band = plotW / n;
    const barW = Math.max(8, band - gap);

    const items: BarItem[] = [];

    for (let i = 0; i < labels.length; i++) {
      const label = String(labels[i] ?? '');
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);

      const x = padL + i * band + (band - barW) / 2;

      const h = maxV > 0 ? (mean / maxV) * plotH : 0;
      const y = padT + (plotH - h);

      const errTop = mean + std;
      const errBot = Math.max(0, mean - std);

      const errY1 = padT + (plotH - (errTop / maxV) * plotH);
      const errY2 = padT + (plotH - (errBot / maxV) * plotH);

      items.push({
        label,
        mean,
        std,
        x,
        y,
        w: barW,
        h,
        errY1,
        errY2,
      });
    }

    return items;
  });

  // ---- Line chart (threads scalability) ----
  readonly threadLineMax = computed(() => {
    const res = this.result();
    if (!res) return 1;

    const tc = res.line_chart?.thread_counts?.length ? res.line_chart.thread_counts : this.multiRows().map((r) => r.threadCount);
    const means = res.line_chart?.means_ms?.length ? res.line_chart.means_ms : this.multiRows().map((r) => r.stats.mean_ms);
    const stds = res.line_chart?.stds_ms?.length ? res.line_chart.stds_ms : this.multiRows().map((r) => r.stats.std_ms);

    let mx = 1;
    for (let i = 0; i < tc.length; i++) {
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);
      mx = Math.max(mx, mean + std);
    }
    return mx;
  });

  readonly threadLineTicks = computed<SvgTick[]>(() => {
    const H = this.LINE_H;

    const padT = 16;
    const padB = 44;

    const plotH = H - padT - padB;
    const maxV = this.threadLineMax();

    const ticks: SvgTick[] = [];
    const steps = 4;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const value = maxV * t;
      const y = padT + (1 - t) * plotH;
      ticks.push({ y, value });
    }
    return ticks;
  });

  readonly threadLineItems = computed<LineItem[]>(() => {
    const res = this.result();
    if (!res) return [];

    const workers =
      res.line_chart?.thread_counts?.length ? res.line_chart.thread_counts : this.multiRows().map((r) => r.threadCount);
    const means =
      res.line_chart?.means_ms?.length ? res.line_chart.means_ms : this.multiRows().map((r) => r.stats.mean_ms);
    const stds =
      res.line_chart?.stds_ms?.length ? res.line_chart.stds_ms : this.multiRows().map((r) => r.stats.std_ms);

    const W = this.LINE_W;
    const H = this.LINE_H;

    const padL = 44;
    const padR = 16;
    const padT = 16;
    const padB = 44;

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const maxV = this.threadLineMax();
    const n = workers.length;

    if (n === 0) return [];

    const items: LineItem[] = [];
    for (let i = 0; i < n; i++) {
      const workerCount = Number(workers[i] ?? 0);
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);

      const x = n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW;
      const y = padT + (plotH - (mean / maxV) * plotH);

      const errTop = mean + std;
      const errBot = Math.max(0, mean - std);
      const errY1 = padT + (plotH - (errTop / maxV) * plotH);
      const errY2 = padT + (plotH - (errBot / maxV) * plotH);

      items.push({ workerCount, mean, std, x, y, errY1, errY2 });
    }

    return items;
  });

  readonly threadLinePolyline = computed(() => {
    const items = this.threadLineItems();
    if (items.length < 2) return '';
    return items.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  });

  // ---- Line chart (process scalability) ----
  readonly processLineMax = computed(() => {
    const res = this.result();
    if (!res) return 1;

    const wc = res.process_line_chart?.thread_counts?.length
      ? res.process_line_chart.thread_counts
      : this.processRows().map((r) => r.processCount);

    const means = res.process_line_chart?.means_ms?.length
      ? res.process_line_chart.means_ms
      : this.processRows().map((r) => r.stats.mean_ms);

    const stds = res.process_line_chart?.stds_ms?.length
      ? res.process_line_chart.stds_ms
      : this.processRows().map((r) => r.stats.std_ms);

    let mx = 1;
    for (let i = 0; i < wc.length; i++) {
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);
      mx = Math.max(mx, mean + std);
    }
    return mx;
  });

  readonly processLineTicks = computed<SvgTick[]>(() => {
    const H = this.LINE_H;

    const padT = 16;
    const padB = 44;

    const plotH = H - padT - padB;
    const maxV = this.processLineMax();

    const ticks: SvgTick[] = [];
    const steps = 4;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const value = maxV * t;
      const y = padT + (1 - t) * plotH;
      ticks.push({ y, value });
    }
    return ticks;
  });

  readonly processLineItems = computed<LineItem[]>(() => {
    const res = this.result();
    if (!res) return [];

    const workers =
      res.process_line_chart?.thread_counts?.length
        ? res.process_line_chart.thread_counts
        : this.processRows().map((r) => r.processCount);

    const means =
      res.process_line_chart?.means_ms?.length
        ? res.process_line_chart.means_ms
        : this.processRows().map((r) => r.stats.mean_ms);

    const stds =
      res.process_line_chart?.stds_ms?.length
        ? res.process_line_chart.stds_ms
        : this.processRows().map((r) => r.stats.std_ms);

    const W = this.LINE_W;
    const H = this.LINE_H;

    const padL = 44;
    const padR = 16;
    const padT = 16;
    const padB = 44;

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const maxV = this.processLineMax();
    const n = workers.length;

    if (n === 0) return [];

    const items: LineItem[] = [];
    for (let i = 0; i < n; i++) {
      const workerCount = Number(workers[i] ?? 0);
      const mean = Number(means[i] ?? 0);
      const std = Number(stds[i] ?? 0);

      const x = n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW;
      const y = padT + (plotH - (mean / maxV) * plotH);

      const errTop = mean + std;
      const errBot = Math.max(0, mean - std);
      const errY1 = padT + (plotH - (errTop / maxV) * plotH);
      const errY2 = padT + (plotH - (errBot / maxV) * plotH);

      items.push({ workerCount, mean, std, x, y, errY1, errY2 });
    }

    return items;
  });

  readonly processLinePolyline = computed(() => {
    const items = this.processLineItems();
    if (items.length < 2) return '';
    return items.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  });

  constructor() {
    effect(() => {
      const incoming = this.datasetId();
      if (!incoming) return;

      const current = this.form.controls.dataset_id.getRawValue().trim();
      if (!current) {
        this.form.controls.dataset_id.setValue(incoming);
      }
    });
  }

  run(): void {
    this.error.set(null);
    this.result.set(null);

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();
    const datasetId = v.dataset_id.trim();
    const threadCounts = this.parseCounts(v.thread_counts_text);
    const processCounts = this.parseCounts(v.process_counts_text);

    const req: BenchmarkRequest = {
      dataset_id: datasetId,
      runs: v.runs,
      mode: v.mode,
      thread_counts: threadCounts,
      process_counts: processCounts,
    };

    this.isRunning.set(true);

    this.api
      .runBenchmark(req)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => {
          this.result.set(res);
          this.isRunning.set(false);
        },
        error: (err) => {
          this.error.set(this.httpErrorToText(err));
          this.isRunning.set(false);
        },
      });
  }

  clear(): void {
    this.error.set(null);
    this.result.set(null);
  }

  // ---- helpers ----
  private parseCounts(text: string): number[] {
    const parts = text
      .split(/[\s,;]+/g)
      .map((x) => x.trim())
      .filter(Boolean);

    const nums = parts
      .map((p) => Number(p))
      .filter((n) => Number.isFinite(n) && n >= 1)
      .map((n) => Math.floor(n));

    return Array.from(new Set(nums)).sort((a, b) => a - b);
  }

  private httpErrorToText(err: unknown): string {
    const e = err as any;
    if (e?.error?.detail) return String(e.error.detail);
    if (e?.message) return String(e.message);
    return 'Request failed';
  }
}
