import { api } from '../../dashboard/api/client'
import type { LatestOut } from '../../dashboard/api/types'
import { useApi } from '../../dashboard/api/useApi'
import { StatCard, type CardData } from '../../dashboard/components/StatCard'
import { ErrorBox, Spinner, StateChip } from '../../dashboard/components/ui'
import { useDashboard } from '../../dashboard/context'
import { useSeries } from '../../dashboard/hooks'
import { num } from '../../dashboard/lib/data'

const CARDS = ['temp_c', 'vibration', 'ae_cps', 'current_rms_raw', 'mic_spectral_centroid_hz']

export default function Overview() {
  const { pumpId, tick, status, fieldMeta } = useDashboard()
  const latest = useApi<LatestOut>(pumpId ? `latest:${pumpId}` : null, (s) => api.latest(pumpId!, s), tick)
  const series = useSeries('mech', CARDS)

  if (latest.loading) return <Spinner label="Loading latest readings" />
  if (latest.error) return <ErrorBox error={latest.error} onRetry={latest.reload} />
  const data = latest.data
  if (!data) return null

  const a1 = data.nodes.a1
  const s = status.data?.nodes.a1

  const cards: CardData[] = CARDS.map((f) => {
    const m = fieldMeta(f)
    const derived = f === 'vibration' ? data.derived.vibration : undefined
    const value = derived ? derived.value : num(a1?.fields[f])
    return {
      label: m?.label ?? f,
      unit: m?.unit ?? '',
      description: m?.description ?? '',
      value,
      ageS: derived ? derived.age_s : (a1?.fields[f]?.age_s ?? null),
      points: series.data?.series[f] ?? [],
      series: series.data,
      badges: [...(derived ? (['derived'] as const) : []), ...(value === null ? (['na'] as const) : [])],
      note: value === null ? (derived?.note ?? 'Not reported recently') : undefined,
    }
  })

  return (
    <div className="db-page">
      {!a1?.last_seen && (
        <div className="db-notice">
          InfluxDB has no mechanical (A1) data for pump <strong>{pumpId}</strong> in the last 30 days.
        </div>
      )}
      <div className="db-chips">
        <StateChip
          label="A1 · Mechanical node"
          state={s?.state ?? 'offline'}
          lastSeen={s?.last_seen ?? a1?.last_seen}
          ageS={s?.age_s ?? a1?.age_s}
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
