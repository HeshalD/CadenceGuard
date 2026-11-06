import type { FeaturesMetaOut } from '../../dashboard/api/types'
import { AGGREGATIONS, OPERATORS, type Rule } from './types'

/** Names that reach InfluxDB (pump IDs, field names): the backend and the database enforce the same rule. */
export const NAME_RE = /^[A-Za-z0-9_-]{1,64}$/
export const NAME_HINT = 'Use letters, digits, underscores or hyphens only (up to 64 characters, no spaces).'

export function formatDuration(s: number): string {
  if (s >= 3600 && s % 3600 === 0) return `${s / 3600} h`
  if (s >= 60 && s % 60 === 0) return `${s / 60} min`
  return `${s} s`
}

/** The rule as a sentence an operator can read: "Temperature (average over 5 min) is above 80 °C for at least 2 min". */
export function ruleSummary(r: Rule, meta: FeaturesMetaOut | undefined): string {
  const field = meta?.fields[r.field]
  const label = field?.label ?? r.field
  const unit = field && field.unit && field.unit !== 'bool' ? ` ${field.unit}` : ''
  const agg =
    r.agg === 'last'
      ? ''
      : ` (${AGGREGATIONS.find((a) => a.value === r.agg)?.label ?? r.agg} over ${formatDuration(r.window_s)})`
  const op = OPERATORS.find((o) => o.value === r.op)?.words ?? r.op
  const hold = r.for_s > 0 ? ` for at least ${formatDuration(r.for_s)}` : ''
  return `${label}${agg} ${op} ${r.threshold}${unit}${hold}`
}
