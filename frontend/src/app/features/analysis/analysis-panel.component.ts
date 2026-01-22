import { ChangeDetectionStrategy, Component, DestroyRef, Input, computed, effect, inject, signal } from '@angular/core';
import { timer } from 'rxjs';
import { exhaustMap } from 'rxjs/operators';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { JobResultResponse, JobStatusResponse } from '../../core/api.types';
import { httpErrorToText, toPolylinePoints } from '../../shared/ui.helpers';

export type AnalysisMode = 'mono' | 'multi' | 'process';

@Component({
  selector: 'app-analysis-panel',
  standalone: true,
  templateUrl: './analysis-panel.component.html',
  styleUrl: './analysis-panel.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AnalysisPanelComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  @Input({ required: true }) title = '';
  @Input({ required: true }) mode: AnalysisMode = 'mono';

  @Input() datasetId: string | null = null;
  @Input() threadCount = 4;
  @Input() processCount = 4;

  @Input() pollMs = 150;

  readonly jobId = signal<string | null>(null);
  readonly status = signal<JobStatusResponse | null>(null);
  readonly result = signal<JobResultResponse | null>(null);
  readonly error = signal<string | null>(null);
  readonly isPolling = signal(false);

  readonly cpuPoints = computed(() => toPolylinePoints(this.result(), 'cpu_percent', 0));
  readonly memPoints = computed(() => toPolylinePoints(this.result(), 'rss_mb', null));

  private stopPollingFn: (() => void) | null = null;

  constructor() {
    // ✅ Correct: react to jobId changes outside of template rendering
    effect(
      () => {
        const id = this.jobId();
        this.bindPolling(id);
      },
      { allowSignalWrites: true }
    );
  }

  start(): void {
    const ds = (this.datasetId ?? '').trim();
    if (!ds) {
      this.error.set('Dataset ID is required');
      return;
    }

    this.reset();

    if (this.mode === 'mono') {
      this.api.startMono({ dataset_id: ds }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
        next: (res) => this.jobId.set(res.job_id),
        error: (err) => this.error.set(httpErrorToText(err)),
      });
      return;
    }

    if (this.mode === 'multi') {
      const tc = Number(this.threadCount);
      this.api.startMulti({ dataset_id: ds, thread_count: tc }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
        next: (res) => this.jobId.set(res.job_id),
        error: (err) => this.error.set(httpErrorToText(err)),
      });
      return;
    }

    // process
    const pc = Number(this.processCount);
    this.api.startProcess({ dataset_id: ds, process_count: pc }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => this.jobId.set(res.job_id),
      error: (err) => this.error.set(httpErrorToText(err)),
    });
  }

  stopPolling(): void {
    if (this.stopPollingFn) this.stopPollingFn();
  }

  // ---- polling ----
  private bindPolling(jobId: string | null): void {
    if (this.stopPollingFn) this.stopPollingFn();
    if (!jobId) return;

    this.isPolling.set(true);

    const sub = timer(0, this.pollMs)
      .pipe(takeUntilDestroyed(this.destroyRef), exhaustMap(() => this.api.getJobStatus(jobId)))
      .subscribe({
        next: (st) => {
          this.status.set(st);

          if (st.state === 'error') {
            this.error.set(st.error_message ?? 'Job failed');
            this.isPolling.set(false);
            sub.unsubscribe();
            return;
          }

          if (st.state === 'done') {
            this.isPolling.set(false);
            sub.unsubscribe();

            this.api.getJobResult(jobId).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
              next: (res) => this.result.set(res),
              error: (err) => this.error.set(httpErrorToText(err)),
            });
          }
        },
        error: (err) => {
          this.error.set(httpErrorToText(err));
          this.isPolling.set(false);
          sub.unsubscribe();
        },
      });

    this.stopPollingFn = () => {
      if (!sub.closed) sub.unsubscribe();
      this.isPolling.set(false);
    };
  }

  private reset(): void {
    if (this.stopPollingFn) this.stopPollingFn();
    this.jobId.set(null);
    this.status.set(null);
    this.result.set(null);
    this.error.set(null);
    this.isPolling.set(false);
  }
}
