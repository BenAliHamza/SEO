import { ChangeDetectionStrategy, Component, computed, signal } from '@angular/core';

import type { DatasetCreateResponse } from './core/api.types';
import { DatasetGeneratorComponent } from './features/dataset/dataset-generator.component';
import { RunConfig, RunConfigComponent } from './features/run-config/run-config.component';
import { AnalysisPanelComponent } from './features/analysis/analysis-panel.component';
import { BenchmarkComponent } from './features/benchmark/benchmark.component';
import { RaceDemoComponent } from './features/race-demo/race-demo.component';
import { DeadlockDemoComponent } from './features/deadlock-demo/deadlock-demo.component';
import { IODemoComponent } from './features/io-demo/io-demo.component';
import { OverheadDemoComponent } from './features/overhead-demo/overhead-demo.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    DatasetGeneratorComponent,
    RunConfigComponent,
    AnalysisPanelComponent,
    BenchmarkComponent,
    RaceDemoComponent,
    DeadlockDemoComponent,
    IODemoComponent,
    OverheadDemoComponent,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  readonly dataset = signal<DatasetCreateResponse | null>(null);

  readonly runConfig = signal<RunConfig>({
    dataset_id: '',
    thread_count: 4,
    process_count: 4,
  });

  readonly activeDatasetId = computed(() => {
    const fromCfg = (this.runConfig().dataset_id ?? '').trim();
    if (fromCfg) return fromCfg;

    const ds = this.dataset();
    return ds?.dataset_id ?? null;
  });

  onDatasetCreated(res: DatasetCreateResponse): void {
    this.dataset.set(res);

    this.runConfig.set({
      ...this.runConfig(),
      dataset_id: res.dataset_id,
    });
  }

  onRunConfigChange(cfg: RunConfig): void {
    this.runConfig.set(cfg);
  }
}
