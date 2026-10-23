import type {
  FeaturesMetaOut,
  FieldsOut,
  FusedFieldsOut,
  FusedLatestOut,
  HealthOut,
  LatestOut,
  Measurement,
  PumpsOut,
  QualityOut,
  SeriesOut,
  StatusOut,
} from './types'

// Same origin in production; Vite proxies /api in development.
const BASE = '/api/v1/monitoring'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type Params = Record<string, string | undefined>

async function get<T>(path: string, params: Params = {}, signal?: AbortSignal): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined) qs.set(k, v)
  const url = `${BASE}${path}${qs.size ? `?${qs}` : ''}`
  let res: Response
  try {
    res = await fetch(url, { signal, headers: { Accept: 'application/json' } })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'Cannot reach the CadenceGuard API.')
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

export const api = {
  health: (s?: AbortSignal) => get<HealthOut>('/health', {}, s),
  pumps: (s?: AbortSignal) => get<PumpsOut>('/pumps', {}, s),
  meta: (s?: AbortSignal) => get<FeaturesMetaOut>('/meta/features', {}, s),
  fields: (measurement: Measurement, pump_id: string, s?: AbortSignal) =>
    get<FieldsOut>('/fields', { measurement, pump_id }, s),
  latest: (pump_id: string, s?: AbortSignal) => get<LatestOut>('/latest', { pump_id }, s),
  status: (pump_id: string, s?: AbortSignal) => get<StatusOut>('/status', { pump_id }, s),
  series: (
    measurement: Measurement,
    pump_id: string,
    fields: string[],
    start: string,
    s?: AbortSignal,
  ) =>
    get<SeriesOut>(
      '/series',
      { measurement, pump_id, fields: fields.join(','), start, window: 'auto' },
      s,
    ),
  quality: (pump_id: string, start: string, s?: AbortSignal) =>
    get<QualityOut>('/quality', { pump_id, start }, s),
  fusedFields: (pump_id: string, s?: AbortSignal) => get<FusedFieldsOut>('/fused/fields', { pump_id }, s),
  fusedLatest: (pump_id: string, s?: AbortSignal) => get<FusedLatestOut>('/fused/latest', { pump_id }, s),
  fusedSeries: (pump_id: string, fields: string[], start: string, s?: AbortSignal) =>
    get<SeriesOut>('/fused/series', { pump_id, fields: fields.join(','), start, window: 'auto' }, s),
}
