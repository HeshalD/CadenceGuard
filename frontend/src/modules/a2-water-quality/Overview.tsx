import { api } from '../../dashboard/api/client'
import type { LatestOut, SeriesOut } from '../../dashboard/api/types'
import { useApi } from '../../dashboard/api/useApi'
import { StatCard, type CardData } from '../../dashboard/components/StatCard'
import { ErrorBox, Spinner, StateChip } from '../../dashboard/components/ui'
import { useDashboard } from '../../dashboard/context'
import { useSeries } from '../../dashboard/hooks'
import { num } from '../../dashboard/lib/data'

// Calibrated field, then the raw reading shown (with an UNCALIBRATED badge) if calibration is absent.
const CARDS: { field: string; raw: string | null }[] = [
  { field: 'ph', raw: 'ph_mv' },
  { field: 'turbidity_ntu', raw: 'turbidity_mv' },
  { field: 'tds_ppm', raw: 'tds_mv' },
  { field: 'conductivity', raw: null },
  { field: 'flow_lpm', raw: 'flow_pulses' },
]

export default function Overview() {
  const { pumpId, tick, status, fieldMeta } = useDashboard()
  const latest = useApi<LatestOut>(pumpId ? `latest:${pumpId}` : null, (s) => api.latest(pumpId!, s), tick)
  const cal = useSeries('water', CARDS.map((c) => c.field))
  const raw = useSeries('water', CARDS.flatMap((c) => (c.raw ? [c.raw] : [])))

  if (latest.loading) return <Spinner label="Loading latest readings" />
  if (latest.error) return <ErrorBox error={latest.error} onRetry={latest.reload} />
  const data = latest.data
  if (!data) return null

  const a2 = data.nodes.a2
  const s = status.data?.nodes.a2

  const cards: CardData[] = CARDS.map(({ field, raw: rawField }) => {
    const m = fieldMeta(field)
    const isConductivity = field === 'conductivity'
    const derived = isConductivity ? data.derived.conductivity : undefined
    const calValue = derived ? derived.value : num(a2?.fields[field])
    const base = { label: m?.label ?? field, description: m?.description ?? '' }

    if (calValue !== null) {
      return {
        ...base,
        unit: m?.unit ?? '',
        value: calValue,
        ageS: derived ? derived.age_s : (a2?.fields[field]?.age_s ?? null),
        points: cal.data?.series[field] ?? [],
        series: cal.data as SeriesOut | undefined,
        badges: isConductivity ? ['derived'] : [],
        note: isConductivity ? 'derived from TDS' : undefined,
      }
    }
    const rawValue = rawField ? num(a2?.fields[rawField]) : null
    if (rawField && rawValue !== null) {
      const rm = fieldMeta(rawField)
      return {
        ...base,
        unit: rm?.unit ?? '',
        value: rawValue,
        ageS: a2?.fields[rawField]?.age_s ?? null,
        points: raw.data?.series[rawField] ?? [],
        series: raw.data,
        badges: ['uncal'],
        note: `showing ${rm?.label ?? rawField}`,
      }
    }
    return {
      ...base,
      unit: m?.unit ?? '',
      value: null,
      ageS: null,
      points: [],
      badges: isConductivity ? ['na', 'derived'] : ['na'],
      note: isConductivity ? (derived?.note ?? 'derived from TDS') : 'Not reported recently',
    }
  })

  return (
    <div className="db-page">
      {!a2?.last_seen && (
        <div className="db-notice">
          InfluxDB has no water-quality (A2) data for pump <strong>{pumpId}</strong> in the last 30 days.
        </div>
      )}
      <div className="db-chips">
        <StateChip
          label="A2 · Water node"
          state={s?.state ?? 'offline'}
          lastSeen={s?.last_seen ?? a2?.last_seen}
          ageS={s?.age_s ?? a2?.age_s}
          detail={s ? `${s.messages_10m}/${s.expected_10m} msgs in 10 min` : undefined}
        />
      </div>
      <div className="db-cards">
        {cards.map((c) => (
          <StatCard key={c.label} c={c} />
        ))}
      </div>
    </div>
  )
}
