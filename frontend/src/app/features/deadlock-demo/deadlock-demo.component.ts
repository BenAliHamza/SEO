import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { DeadlockDemoRequest, DeadlockDemoResponse } from '../../core/api.types';
import { httpErrorToText } from '../../shared/ui.helpers';

@Component({
  selector: 'app-deadlock-demo',
  imports: [ReactiveFormsModule],
  templateUrl: './deadlock-demo.component.html',
  styleUrl: './deadlock-demo.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeadlockDemoComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly form = new FormGroup({
    iterations: new FormControl(1, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    hold_ms: new FormControl(2, { nonNullable: true, validators: [Validators.required, Validators.min(0)] }),
    timeout_ms: new FormControl(600, { nonNullable: true, validators: [Validators.required, Validators.min(50)] }),
  });

  readonly isRunning = signal(false);
  readonly error = signal<string | null>(null);
  readonly result = signal<DeadlockDemoResponse | null>(null);

  readonly buggyDeadlocked = computed(() => this.result()?.buggy.deadlocked ?? null);
  readonly fixedDeadlocked = computed(() => this.result()?.fixed.deadlocked ?? null);

  readonly buggyBadge = computed(() => {
    const v = this.buggyDeadlocked();
    if (v === null) return null;
    return v ? 'deadlocked' : 'no deadlock';
  });

  readonly fixedBadge = computed(() => {
    const v = this.fixedDeadlocked();
    if (v === null) return null;
    return v ? 'deadlocked' : 'ok';
  });

  run(): void {
    this.error.set(null);
    this.result.set(null);

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();

    const req: DeadlockDemoRequest = {
      iterations: v.iterations,
      hold_ms: v.hold_ms,
      timeout_ms: v.timeout_ms,
    };

    this.isRunning.set(true);

    this.api
      .runDeadlockDemo(req)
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
}
