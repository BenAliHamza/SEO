import { ChangeDetectionStrategy, Component, DestroyRef, EventEmitter, Input, Output, inject } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

export type RunConfig = {
  dataset_id: string;
  thread_count: number;
  process_count: number;
};

@Component({
  selector: 'app-run-config',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './run-config.component.html',
  styleUrl: './run-config.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RunConfigComponent {
  private readonly destroyRef = inject(DestroyRef);

  private _datasetId: string | null = null;

  @Input()
  set datasetId(value: string | null) {
    this._datasetId = value;

    const incoming = (value ?? '').trim();
    if (!incoming) return;

    const current = this.form.controls.dataset_id.getRawValue().trim();
    // ✅ auto-fill ONLY if empty (don’t overwrite user input)
    if (!current) {
      this.form.controls.dataset_id.setValue(incoming);
    }
  }
  get datasetId(): string | null {
    return this._datasetId;
  }

  @Output() configChange = new EventEmitter<RunConfig>();

  readonly form = new FormGroup({
    dataset_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    thread_count: new FormControl(4, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    process_count: new FormControl(4, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
  });

  constructor() {
    // Emit on changes (and initial state)
    this.form.valueChanges.pipe(takeUntilDestroyed(this.destroyRef)).subscribe(() => this.emit());
    this.emit();
  }

  private emit(): void {
    const v = this.form.getRawValue();
    this.configChange.emit({
      dataset_id: v.dataset_id,
      thread_count: v.thread_count,
      process_count: v.process_count,
    });
  }
}
