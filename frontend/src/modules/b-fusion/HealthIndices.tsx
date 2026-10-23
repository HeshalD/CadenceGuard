import { useDashboard } from '../../dashboard/context'
import { api } from '../../dashboard/api/client'
import type { FieldMeta, SeriesOut } from '../../dashboard/api/types'
import { useApi } from '../../dashboard/api/useApi'
import { FlagStrip, SeriesTable, TimeChart } from '../../dashboard/components/charts'
import { Empty, ErrorBox, Panel, Spinner } from '../../dashboard/components/ui'
import { useCsv } from '../../dashboard/hooks'
import { SERIES_COLORS, formatAge, formatValue, hasAnyPoints } from '../../dashboard/lib/data'

// Field names come from InfluxDB; these two are charted when present.
const INDICES = [
  { field: 'pump_stress_index', flag: 'psi_available', title: 'Pump Stress Index (PSI)' },
  { field: 'water_aggression_index', flag: 'wai_available', title: 'Water Aggression Index (WAI)' },
]

const fusedMeta = (f: string): FieldMeta => ({
  family: 'fused',
  label: f.replace(/_/g, ' '),
  unit: '',
  description: 'Fused feature from Component B (fused_features bucket).',
  measurement: 'fused_features',
  axis: null,
  derived: false,
})

export default function Health() {
  const { pumpId, range, tick } = useDashboard()
  const fields = useApi(pumpId ? `fused-fields:${pumpId}` : null, (s) => api.fusedFields(pumpId!, s), tick)
  const latest = useApi(pumpId ? `fused-latest:${pumpId}` : null, (s) => api.fusedLatest(pumpId!, s), tick)
  const names = new Set(fields.data?.fields.map((f) => f.name) ?? [])
  const charted = INDICES.filter((i) => names.has(i.field))
  const want = charted.flatMap((i) => (names.has(i.flag) ? [i.field, i.flag] : [i.field]))
  const series = useApi(
    pumpId && want.length ? `fused-series:${pumpId}:${range.start}:${want.join(',')}` : null,
    (s) => api.fusedSeries(pumpId!, want, range.start, s),
    tick,
  )
  const csv = useCsv()

  if (fields.loading) return <Spinner label="Looking for fused features" />
  if (fields.error) return <ErrorBox error={fields.error} onRetry={fields.reload} />
  if (!fields.data?.fields.length) {
    return (
      <Empty>
        No fused data yet for pump <strong>{pumpId}</strong>. Component B hasn’t written any
        fused_features in the last 7 days.
      </Empty>
    )
  }

  const l = latest.data
  return (
    <div className="db-page">
      {l && (
        <p className="db-lede">
          Data source: <strong>{l.data_sources.join(', ') || 'not tagged'}</strong>
          {l.feature_versions.length > 0 && (
            <>
              {' '}· feature version <strong>{l.feature_versions.join(', ')}</strong>
            </>
          )}
        </p>
      )}
      <div className="db-grid db-grid--two">
        {charted.length === 0 && (
          <div className="db-notice">Neither pump_stress_index nor water_aggression_index has been written yet.</div>
        )}
        {charted.map((ix) => (
          <IndexChart key={ix.field} ix={ix} state={series} onCsv={(d) => csv(ix.field, d, [ix.field])} />
        ))}
      </div>

      <Panel
        title="Latest fused values"
        subtitle="Every field in fused_features for this pump, newest value of each"
        loading={latest.loading}
        error={latest.error}
        onRetry={latest.reload}
        empty={!latest.loading && !latest.error && !Object.keys(l?.fields ?? {}).length}
        emptyText="No fused data yet"
        className="db-panel--wide"
      >
        {l && (
          <div className="db-table-wrap">
            <table className="db-table">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Value</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(l.fields)
                  .sort(([a], [b]) => a.localeCompare(b))
                  .map(([name, v]) => (
                    <tr key={name}>
                      <td>
                        <code>{name}</code>
                      </td>
                      <td>{typeof v.value === 'number' ? formatValue(v.value) : String(v.value)}</td>
                      <td>{formatAge(v.age_s)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  )
}

function IndexChart({
  ix,
  state,
  onCsv,
}: {
  ix: (typeof INDICES)[number]
  state: ReturnType<typeof useApi<SeriesOut>>
  onCsv: (d: SeriesOut) => void
}) {
  const d = state.data
  const empty = !state.loading && !state.error && !hasAnyPoints(d, [ix.field])
  return (
    <Panel
      title={ix.title}
      subtitle={ix.field}
      loading={state.loading}
      refreshing={state.refreshing}
      error={state.error}
      onRetry={state.reload}
      empty={empty}
      onCsv={d ? () => onCsv(d) : undefined}
      table={d ? () => <SeriesTable series={d} fields={[ix.field]} meta={fusedMeta} /> : undefined}
    >
      {d && (
        <>
          <TimeChart series={d} fields={[ix.field]} colors={{ [ix.field]: SERIES_COLORS[0] }} meta={fusedMeta} yLabel="index" height={200} />
          {d.series[ix.flag] && (
            <FlagStrip
              label={ix.flag}
              points={d.series[ix.flag]}
              windowS={d.window_s}
              start={d.start}
              stop={d.stop}
              trueLabel="available"
              falseLabel="unavailable"
            />
          )}
        </>
      )}
    </Panel>
  )
}
