import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { RaceDemoRequest, RaceDemoResponse } from '../../core/api.types';
import { httpErrorToText } from '../../shared/ui.helpers';

@Component({
  selector: 'app-race-demo',
  imports: [ReactiveFormsModule],
  templateUrl: './race-demo.component.html',
  styleUrl: './race-demo.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RaceDemoComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly form = new FormGroup({
    thread_count: new FormControl(8, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    iterations: new FormControl(250_000, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    yield_every: new FormControl(1024, { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
  });

  readonly isRunning = signal(false);
  readonly error = signal<string | null>(null);
  readonly result = signal<RaceDemoResponse | null>(null);

  readonly buggyMismatch = computed(() => {
    const r = this.result();
    if (!r) return null;
    return r.buggy.value !== r.expected;
  });

  readonly fixedOk = computed(() => {
    const r = this.result();
    if (!r) return null;
    return r.fixed.value === r.expected;
  });

  run(): void {
    this.error.set(null);
    this.result.set(null);

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();

    const req: RaceDemoRequest = {
      thread_count: v.thread_count,
      iterations: v.iterations,
      yield_every: v.yield_every,
    };

    this.isRunning.set(true);

    this.api
      .runRaceDemo(req)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => {
          this.result.set(res);
          this.isRunning.set(false);
        },
        error: (err) => {
          this.error.set(httpErrorToText(err));
          this.isRunning.set(false);
        },
      });
  }

  clear(): void {
    this.error.set(null);
    this.result.set(null);
  }
}
