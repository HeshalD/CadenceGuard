import { api } from './api/client'
import type { FieldMeta, Measurement, SeriesOut } from './api/types'
import { useApi, type ApiState } from './api/useApi'
import { useDashboard } from './context'
import { downloadText, seriesToCsv } from './lib/data'

/** Series for the selected pump and range; refetches on the global refresh tick. */
export function useSeries(measurement: Measurement, fields: string[]): ApiState<SeriesOut> {
  const { pumpId, range, tick } = useDashboard()
  const key = pumpId && fields.length ? `series:${measurement}:${pumpId}:${range.start}:${fields.join(',')}` : null
  return useApi(key, (s) => api.series(measurement, pumpId!, fields, range.start, s), tick)
}

export function useCsv() {
  const { pumpId, range, fieldMeta } = useDashboard()
  return (name: string, series: SeriesOut, fields: string[]) => {
    const meta: Record<string, FieldMeta | undefined> = {}
    for (const f of fields) meta[f] = fieldMeta(f)
    const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-')
    downloadText(`cadenceguard_${pumpId}_${name}_${range.key}_${stamp}.csv`, seriesToCsv(series, fields, meta))
  }
}
