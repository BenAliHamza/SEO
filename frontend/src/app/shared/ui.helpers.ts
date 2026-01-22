import type { JobResultResponse, ResourceSample } from '../core/api.types';

export function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null;
}

export function httpErrorToText(err: unknown): string {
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

export function parseEndpoints(text: string): string[] {
  const lines = text
    .split('\n')
    .map((s) => s.trim())
    .filter((s) => s.length > 0);

  return lines.length ? lines : ['/'];
}

export function toPolylinePoints(
  result: JobResultResponse | null,
  key: 'cpu_percent' | 'rss_mb',
  minOverride: number | null
): string {
  const samples: ResourceSample[] = result?.resource_samples ?? [];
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
