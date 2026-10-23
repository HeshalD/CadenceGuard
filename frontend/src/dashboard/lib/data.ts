import type { FieldMeta, LatestValue, Point, SeriesOut } from '../api/types'

export interface RangeOption {
  key: string
  start: string
  label: string
}

export const RANGES: RangeOption[] = [
  { key: '15m', start: '-15m', label: '15m' },
  { key: '1h', start: '-1h', label: '1h' },
  { key: '6h', start: '-6h', label: '6h' },
  { key: '24h', start: '-24h', label: '24h' },
]

export const REFRESH_MS = 30_000

// Reference categorical palette, validated for CVD separation in this order.
// Slots are assigned by entity (axis / field position), never by rank.
export const SERIES_COLORS = [
  '#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948',
]
export const AXIS_COLORS: Record<string, string> = { x: SERIES_COLORS[0], y: SERIES_COLORS[1], z: SERIES_COLORS[2] }

/** One chart row: epoch ms plus a value (or null = gap) per field. */
export type ChartRow = { t: number } & Record<string, number | null>

/**
 * Merge per-field series into chart rows without inventing data.
 *
 * All fields of one response share window boundaries, so a field absent at a
 * row's timestamp genuinely had no data in that window and becomes `null`
 * (Recharts breaks the line there). Where no field has data for more than
 * 1.5 windows, an all-null row is inserted so the line breaks across the hole.
 */
export function toChartRows(series: Record<string, Point[]>, windowS: number): ChartRow[] {
  const fields = Object.keys(series)
  const byTime = new Map<number, Record<string, number>>()
  for (const f of fields) {
    for (const p of series[f]) {
      const t = Date.parse(p.t)
      const row = byTime.get(t) ?? {}
      row[f] = p.v
      byTime.set(t, row)
    }
  }
  const times = [...byTime.keys()].sort((a, b) => a - b)
  const maxStep = windowS * 1500
  const rows: ChartRow[] = []
  times.forEach((t, i) => {
    if (i > 0 && t - times[i - 1] > maxStep) {
      const gap = { t: times[i - 1] + windowS * 1000 } as ChartRow
      for (const f of fields) gap[f] = null
      rows.push(gap)
    }
    const values = byTime.get(t)!
    const row = { t } as ChartRow
    for (const f of fields) row[f] = f in values ? values[f] : null
    rows.push(row)
  })
  return rows
}

export function hasAnyPoints(s: SeriesOut | undefined, fields?: string[]): boolean {
  if (!s) return false
  return (fields ?? Object.keys(s.series)).some((f) => (s.series[f]?.length ?? 0) > 0)
}

/** CSV of exactly what a chart shows. Missing values are empty cells, never 0. */
export function seriesToCsv(s: SeriesOut, fields: string[], meta: Record<string, FieldMeta | undefined>): string {
  const subset: Record<string, Point[]> = {}
  for (const f of fields) subset[f] = s.series[f] ?? []
  const rows = toChartRows(subset, s.window_s).filter((r) => fields.some((f) => r[f] !== null))
  const header = ['time_utc', ...fields.map((f) => (meta[f]?.unit ? `${f} (${meta[f]!.unit})` : f))]
  const lines = [header.map(csvCell).join(',')]
  for (const r of rows) {
    lines.push([new Date(r.t).toISOString(), ...fields.map((f) => (r[f] === null ? '' : String(r[f])))].map(csvCell).join(','))
  }
  return lines.join('\n') + '\n'
}

function csvCell(v: string): string {
  return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v
}

export function downloadText(filename: string, text: string, type = 'text/csv'): void {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}

// ---- formatting ------------------------------------------------------------

export function formatValue(v: number | null | undefined, unit = ''): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'n/a'
  const abs = Math.abs(v)
  let s: string
  if (abs === 0) s = '0'
  else if (abs >= 1000) s = v.toLocaleString(undefined, { maximumFractionDigits: 0 })
  else if (abs >= 100) s = v.toFixed(1)
  else if (abs >= 1) s = v.toFixed(2)
  else if (abs >= 0.001) s = v.toFixed(4)
  else s = v.toExponential(2)
  return unit && unit !== 'bool' ? `${s} ${unit}` : s
}

export function formatAge(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return 'never'
  if (seconds < 60) return `${Math.round(seconds)} s ago`
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`
  if (seconds < 86_400) return `${(seconds / 3600).toFixed(1)} h ago`
  return `${(seconds / 86_400).toFixed(1)} d ago`
}

export function formatDuration(seconds: number): string {
  if (seconds < 90) return `${Math.round(seconds)} s`
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`
  if (seconds < 172_800) return `${(seconds / 3600).toFixed(1)} h`
  return `${(seconds / 86_400).toFixed(1)} d`
}

export function formatTime(iso: string | number | null | undefined, withDate = true): string {
  if (iso === null || iso === undefined) return '—'
  const d = new Date(iso)
  return d.toLocaleString(undefined, {
    month: withDate ? 'short' : undefined,
    day: withDate ? 'numeric' : undefined,
    hour: '2-digit',
    minute: '2-digit',
    second: withDate ? undefined : '2-digit',
  })
}

export function tickFormatter(rangeS: number): (t: number) => string {
  return (t: number) => {
    const d = new Date(t)
    if (rangeS > 2 * 86_400) return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
    return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  }
}

/** A latest value as a number, or null when absent or not numeric (never 0). */
export function num(v: LatestValue | undefined): number | null {
  return v && typeof v.value === 'number' ? v.value : null
}
