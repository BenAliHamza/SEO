import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { map, switchMap } from 'rxjs/operators';

import { ApiService } from '../../core/api.service';
import type { IOTaskMonoRequest, IOTaskResponse, IOTaskThreadsRequest } from '../../core/api.types';
import { httpErrorToText } from '../../shared/ui.helpers';

@Component({
  selector: 'app-io-demo',
  imports: [ReactiveFormsModule],
  templateUrl: './io-demo.component.html',
  styleUrl: './io-demo.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class IODemoComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly form = new FormGroup({
    tasks: new FormControl(200, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    io_delay_ms: new FormControl(10, { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
    payload_kb: new FormControl(4, { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
    thread_count: new FormControl(8, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
  });

  readonly isRunning = signal(false);
  readonly error = signal<string | null>(null);

  readonly mono = signal<IOTaskResponse | null>(null);
  readonly threads = signal<IOTaskResponse | null>(null);

  readonly speedup = computed(() => {
    const a = this.mono();
    const b = this.threads();
    if (!a || !b) return null;
    if (b.timing_ms <= 0) return null;
    return a.timing_ms / b.timing_ms;
  });

  readonly throughputGain = computed(() => {
    const a = this.mono();
    const b = this.threads();
    if (!a || !b) return null;
    if (a.throughput_tasks_per_s <= 0) return null;
    return b.throughput_tasks_per_s / a.throughput_tasks_per_s;
  });

  run(): void {
    this.error.set(null);
    this.mono.set(null);
    this.threads.set(null);

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();

    const monoReq: IOTaskMonoRequest = {
      tasks: v.tasks,
      io_delay_ms: v.io_delay_ms,
      payload_kb: v.payload_kb,
    };

    const threadsReq: IOTaskThreadsRequest = {
      ...monoReq,
      thread_count: v.thread_count,
    };

    this.isRunning.set(true);

    this.api
      .runIOMono(monoReq)
      .pipe(
        switchMap((monoRes) =>
          this.api.runIOThreads(threadsReq).pipe(map((threadsRes) => ({ monoRes, threadsRes })))
        ),
        takeUntilDestroyed(this.destroyRef)
      )
      .subscribe({
        next: ({ monoRes, threadsRes }) => {
          this.mono.set(monoRes);
          this.threads.set(threadsRes);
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
    this.mono.set(null);
    this.threads.set(null);
  }

  formatX(v: number | null): string {
    if (v == null) return '-';
    if (!Number.isFinite(v)) return '-';
    return v.toFixed(2) + '×';
  }
}
