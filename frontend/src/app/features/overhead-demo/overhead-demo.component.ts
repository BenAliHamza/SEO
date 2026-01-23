import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { BenchmarkStats, OverheadDemoRequest, OverheadDemoResponse } from '../../core/api.types';
import { httpErrorToText } from '../../shared/ui.helpers';

type Row = { workers: number; stats: BenchmarkStats; speedup: number | null };

@Component({
  selector: 'app-overhead-demo',
  imports: [ReactiveFormsModule],
  templateUrl: './overhead-demo.component.html',
  styleUrl: './overhead-demo.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OverheadDemoComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly form = new FormGroup({
    tasks: new FormControl(2000, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    work_iterations: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
    runs: new FormControl(10, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),

    // CSV-friendly inputs (simple for demo/video)
    thread_counts: new FormControl('1,2,4,8', { nonNullable: true, validators: [Validators.required] }),
    process_counts: new FormControl('1,2,4,8', { nonNullable: true, validators: [Validators.required] }),
  });

  readonly isRunning = signal(false);
  readonly error = signal<string | null>(null);
  readonly result = signal<OverheadDemoResponse | null>(null);

  readonly monoMean = computed(() => this.result()?.mono.mean_ms ?? null);

  readonly threadRows = computed<Row[]>(() => {
    const r = this.result();
    if (!r) return [];
    const mono = r.mono?.mean_ms ?? 0;

    const rows: Row[] = Object.entries(r.threads_by_workers ?? {})
      .map(([k, v]) => {
        const workers = Number(k);
        const mean = v?.mean_ms ?? 0;
        const speedup = mean > 0 ? mono / mean : null;
        return { workers, stats: v, speedup };
      })
      .filter((x) => Number.isFinite(x.workers) && x.workers >= 1)
      .sort((a, b) => a.workers - b.workers);

    return rows;
  });

  readonly processRows = computed<Row[]>(() => {
    const r = this.result();
    if (!r) return [];
    const mono = r.mono?.mean_ms ?? 0;

    const rows: Row[] = Object.entries(r.process_by_workers ?? {})
      .map(([k, v]) => {
        const workers = Number(k);
        const mean = v?.mean_ms ?? 0;
        const speedup = mean > 0 ? mono / mean : null;
        return { workers, stats: v, speedup };
      })
      .filter((x) => Number.isFinite(x.workers) && x.workers >= 1)
      .sort((a, b) => a.workers - b.workers);

    return rows;
  });

  private parseCounts(text: string, fallback: number[] = [1, 2, 4, 8]): number[] {
    const raw = String(text ?? '').trim();
    if (!raw) return fallback;

    const parts = raw
      .split(/[,\s]+/g)
      .map((s) => s.trim())
      .filter(Boolean);

    const nums = parts
      .map((p) => Number(p))
      .filter((n) => Number.isFinite(n))
      .map((n) => Math.floor(n))
      .filter((n) => n >= 1);

    const uniqSorted = Array.from(new Set(nums)).sort((a, b) => a - b);
    return uniqSorted.length ? uniqSorted : fallback;
  }

  run(): void {
    this.error.set(null);
    this.result.set(null);

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();

    const req: OverheadDemoRequest = {
      tasks: v.tasks,
      work_iterations: v.work_iterations,
      runs: v.runs,
      thread_counts: this.parseCounts(v.thread_counts),
      process_counts: this.parseCounts(v.process_counts),
    };

    this.isRunning.set(true);

    this.api
      .runOverheadDemo(req)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => {
          this.result.set(res);
          this.isRunning.set(false);
        },
        error: (err: unknown) => {
          this.error.set(httpErrorToText(err));
          this.isRunning.set(false);
        },
      });
  }

  clear(): void {
    this.error.set(null);
    this.result.set(null);
  }

  fmtMs(v: number): string {
    if (!Number.isFinite(v)) return '-';
    return v.toFixed(2);
  }

  fmtX(v: number | null): string {
    if (v == null || !Number.isFinite(v)) return '-';
    return v.toFixed(2) + '×';
  }
}
