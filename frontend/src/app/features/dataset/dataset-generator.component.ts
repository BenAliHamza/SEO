import { ChangeDetectionStrategy, Component, DestroyRef, EventEmitter, Output, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../core/api.service';
import type { DatasetCreateRequest, DatasetCreateResponse } from '../../core/api.types';
import { httpErrorToText, parseEndpoints } from '../../shared/ui.helpers';

type DatasetPresetKey = 'small' | 'medium' | 'large';

type DatasetPreset = Readonly<{
  key: DatasetPresetKey;
  label: string;
  files_count: number;
  lines_per_file: number;
  error_rate: number;
  users_count: number;
}>;

@Component({
  selector: 'app-dataset-generator',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './dataset-generator.component.html',
  styleUrl: './dataset-generator.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DatasetGeneratorComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  @Output() datasetCreated = new EventEmitter<DatasetCreateResponse>();

  readonly dataset = signal<DatasetCreateResponse | null>(null);

  readonly datasetPresets: readonly DatasetPreset[] = [
    { key: 'small', label: 'Small', files_count: 8, lines_per_file: 30_000, error_rate: 0.05, users_count: 2_000 },
    { key: 'medium', label: 'Medium', files_count: 16, lines_per_file: 60_000, error_rate: 0.05, users_count: 5_000 },
    { key: 'large', label: 'Large', files_count: 24, lines_per_file: 90_000, error_rate: 0.05, users_count: 10_000 },
  ] as const;

  readonly form = new FormGroup({
    seed: new FormControl(123, { nonNullable: true, validators: [Validators.required] }),
    files_count: new FormControl(10, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    lines_per_file: new FormControl(50_000, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    error_rate: new FormControl(0.05, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(1)],
    }),
    users_count: new FormControl(2000, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    endpoints_text: new FormControl(['/api/login', '/api/logout', '/api/items', '/api/items/42'].join('\n'), {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });

  applyPreset(key: DatasetPresetKey): void {
    const p = this.datasetPresets.find((x) => x.key === key);
    if (!p) return;

    this.form.patchValue({
      files_count: p.files_count,
      lines_per_file: p.lines_per_file,
      error_rate: p.error_rate,
      users_count: p.users_count,
    });
  }

  generate(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const v = this.form.getRawValue();
    const payload: DatasetCreateRequest = {
      seed: v.seed,
      files_count: v.files_count,
      lines_per_file: v.lines_per_file,
      error_rate: v.error_rate,
      users_count: v.users_count,
      endpoints_pool: parseEndpoints(v.endpoints_text),
    };

    this.api.createDataset(payload).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.dataset.set(res);
        this.datasetCreated.emit(res);
      },
      error: (err) => alert(httpErrorToText(err)),
    });
  }
}
