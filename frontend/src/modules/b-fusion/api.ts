import { ApiError } from '../../dashboard/api/client'

// Mirrors backend/app/components/b_fusion/schemas.py. Keep in sync.

export interface PipelineStateOut {
  next_start: string | null
  file: string
}

export interface WindowOut {
  pump_id: string
  fv: string | null
  feature_versions: string[]
  data_sources: string[]
  hours: number
  bin_s: number
  newest: string | null
  start: string | null
  stop: string | null
  times: string[]
  /** columns[field][i] belongs to times[i]; null = absent in that bin (never 0). */
  columns: Record<string, (boolean | number | null)[]>
  pipeline: PipelineStateOut | null
  generated_at: string
}

export interface TableOut {
  pump_id: string
  fv: string | null
  columns: string[]
  rows: { t: string; values: Record<string, boolean | number | string> }[]
}

const BASE = '/api/v1/b_fusion'

async function get<T>(path: string, params: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') qs.set(k, String(v))
  let res: Response
  try {
    res = await fetch(`${BASE}${path}?${qs}`, { signal, headers: { Accept: 'application/json' } })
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

export const fusionApi = {
  window: (pump_id: string, fv: string | undefined, hours: number, s?: AbortSignal) =>
    get<WindowOut>('/window', { pump_id, fv, hours }, s),
  table: (pump_id: string, fv: string | undefined, hours: number, limit: number, s?: AbortSignal) =>
    get<TableOut>('/table', { pump_id, fv, hours, limit }, s),
}
