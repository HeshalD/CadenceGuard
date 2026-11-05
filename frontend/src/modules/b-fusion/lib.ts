import type { Point } from '../../dashboard/api/types'
import { SERIES_COLORS, toChartRows, type ChartRow } from '../../dashboard/lib/data'
import type { WindowOut } from './api'

export const SENSOR_LABELS: Record<string, string> = {
  turbidity: 'Turbidity',
  conductivity: 'Conductivity',
  tds: 'TDS',
  pH: 'pH',
  vibration: 'Vibration',
  temperature: 'Pump temperature',
  current: 'Motor current',
  rainfall_mm: 'Rainfall (mm/day)',
  humidity_mean_pct: 'Humidity (%)',
}

export const SENSOR_UNITS: Record<string, string> = {
  turbidity: 'NTU',
  tds: 'ppm',
  vibration: 'g',
  temperature: '°C',
  current: 'ADC counts',
  rainfall_mm: 'mm/day',
  humidity_mean_pct: '%',
}

export const INDEX_LABELS: Record<string, string> = {
  water_aggression_index: 'Water Aggression Index',
  pump_stress_index: 'Pump Stress Index',
}

// One colour per entity, the same on every chart of this page.
export const FIELD_COLORS: Record<string, string> = {
  water_aggression_index: SERIES_COLORS[0],
  pump_stress_index: SERIES_COLORS[1],
  turbidity: SERIES_COLORS[2],
  conductivity: SERIES_COLORS[3],
  tds: SERIES_COLORS[6],
  rainfall_mm: '#6b6a66',
}

export const labelOf = (f: string) => INDEX_LABELS[f] ?? SENSOR_LABELS[f] ?? f.replace(/_/g, ' ')

export type Level = 'Normal' | 'Elevated' | 'High' | 'n/a'

/** Same banding as the Streamlit view: >= alert is High, >= warning is Elevated. */
export function level(v: number | null, warn: number, alert: number): Level {
  if (v === null) return 'n/a'
  if (v >= alert) return 'High'
  if (v >= warn) return 'Elevated'
  return 'Normal'
}

export function numbers(w: WindowOut, field: string): (number | null)[] {
  return (w.columns[field] ?? []).map((v) => (typeof v === 'number' ? v : null))
}

export function bools(w: WindowOut, field: string): (boolean | null)[] {
  return (w.columns[field] ?? []).map((v) => (typeof v === 'boolean' ? v : null))
}

/** Chart rows for the given numeric fields; gaps longer than 1.5 bins break the line. */
export function chartRows(w: WindowOut, fields: string[]): ChartRow[] {
  const series: Record<string, Point[]> = {}
  for (const f of fields) {
    const col = numbers(w, f)
    series[f] = []
    w.times.forEach((t, i) => {
      if (col[i] !== null) series[f].push({ t, v: col[i] as number })
    })
  }
  return toChartRows(series, w.bin_s)
}

/** Number of 5-minute bins from the first to the last row, counting bins with no row. */
export function gridLength(w: WindowOut): number {
  if (!w.times.length) return 0
  return Math.round((Date.parse(w.times[w.times.length - 1]) - Date.parse(w.times[0])) / (w.bin_s * 1000)) + 1
}

/** A numeric field laid on that full grid (null where absent), so shifts are in time, not rows. */
function onGrid(w: WindowOut, field: string): (number | null)[] {
  const out: (number | null)[] = new Array(gridLength(w)).fill(null)
  const t0 = Date.parse(w.times[0])
  const col = numbers(w, field)
  w.times.forEach((t, i) => {
    out[Math.round((Date.parse(t) - t0) / (w.bin_s * 1000))] = col[i]
  })
  return out
}

/** Sample standard deviation over the non-null values (pandas' default). */
export function std(values: (number | null)[]): number | null {
  const xs = values.filter((v): v is number => v !== null)
  if (xs.length < 2) return null
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length
  return Math.sqrt(xs.reduce((a, b) => a + (b - mean) ** 2, 0) / (xs.length - 1))
}

/** Pearson correlation over pairs where both values exist (pandas' Series.corr). */
function corr(x: (number | null)[], y: (number | null)[]): number | null {
  const pairs: [number, number][] = []
  for (let i = 0; i < x.length; i++) {
    const a = x[i]
    const b = y[i]
    if (a !== null && b !== null && a !== undefined && b !== undefined) pairs.push([a, b])
  }
  if (pairs.length < 2) return null
  const mx = pairs.reduce((s, p) => s + p[0], 0) / pairs.length
  const my = pairs.reduce((s, p) => s + p[1], 0) / pairs.length
  let sxy = 0
  let sxx = 0
  let syy = 0
  for (const [a, b] of pairs) {
    sxy += (a - mx) * (b - my)
    sxx += (a - mx) ** 2
    syy += (b - my) ** 2
  }
  return sxx === 0 || syy === 0 ? null : sxy / Math.sqrt(sxx * syy)
}

export interface LagPoint {
  lag_h: number
  corr: number
}

/** Correlation between rainfall now and `field` lag hours later, for 0..maxHours in 1 h steps. */
export function crossCorr(w: WindowOut, field: string, maxHours = 72): LagPoint[] {
  const x = onGrid(w, 'rainfall_mm')
  const y = onGrid(w, field)
  const perHour = 3600 / w.bin_s
  const out: LagPoint[] = []
  for (let lag = 0; lag <= maxHours * perHour; lag += perHour) {
    const c = corr(x, y.slice(lag))
    if (c !== null) out.push({ lag_h: lag / perHour, corr: c })
  }
  return out
}
