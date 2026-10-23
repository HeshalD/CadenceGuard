import { useMemo, useState } from 'react'
import { useDashboard } from '../../dashboard/context'
import { api } from '../../dashboard/api/client'
import type { FieldMeta } from '../../dashboard/api/types'
import { useApi } from '../../dashboard/api/useApi'
import { SeriesTable, TimeChart } from '../../dashboard/components/charts'
import { Badge, Panel } from '../../dashboard/components/ui'
import { useCsv, useSeries } from '../../dashboard/hooks'
import { AXIS_COLORS, SERIES_COLORS, hasAnyPoints } from '../../dashboard/lib/data'

const MECH_FAMILIES = ['temperature', 'accel_time', 'accel_bands', 'acoustic_emission', 'microphone', 'current', 'other']
const MAX_PER_CHART = 8

const DEFAULT_SELECTION = [
  'temp_c',
  'vibration',
  ...['std', 'kurtosis', 'crest_factor', 'band_low_energy', 'band_mid_energy', 'band_high_energy'].flatMap((s) =>
    ['x', 'y', 'z'].map((a) => `accel_${a}_${s}`),
  ),
  'ae_cps',
  'ae_band_low',
  'ae_band_mid',
  'ae_band_high',
  'mic_spectral_centroid_hz',
  'mic_band_low',
  'mic_band_mid',
  'mic_band_high',
  'current_rms_raw',
  'current_mean_raw',
]

interface ChartSpec {
  key: string
  title: string
  unit: string
  family: string
  fields: string[]
  colors: Record<string, string>
  labels?: Record<string, string>
}

const otherMeta = (f: string): FieldMeta => ({
  family: 'other',
  label: f,
  unit: '',
  description: 'Not described in features_meta.json.',
  measurement: 'mech',
  axis: null,
  derived: false,
})

export default function Mechanical() {
  const { pumpId, meta } = useDashboard()
  const [selected, setSelected] = useState<string[]>(DEFAULT_SELECTION)
  const [overlay, setOverlay] = useState(true)
  const [query, setQuery] = useState('')
  const present = useApi(pumpId ? `fields:mech:${pumpId}` : null, (s) => api.fields('mech', pumpId!, s))

  // Every known mech field plus anything InfluxDB reports that the metadata doesn't know.
  const catalog = useMemo(() => {
    const out: Record<string, FieldMeta> = {}
    for (const [k, v] of Object.entries(meta?.fields ?? {})) if (v.measurement === 'mech') out[k] = v
    for (const f of present.data?.fields ?? []) if (!out[f]) out[f] = otherMeta(f)
    return out
  }, [meta, present.data])
  const order = Object.keys(catalog)
  const metaOf = (f: string) => catalog[f]
  const presentSet = present.data ? new Set([...present.data.fields, 'vibration']) : null

  const charts = useMemo(() => buildCharts(selected, catalog, order, overlay, meta?.families ?? {}), [selected, catalog, order, overlay, meta])

  const toggle = (f: string) => setSelected((s) => (s.includes(f) ? s.filter((x) => x !== f) : [...s, f]))
  const setFamily = (fam: string, on: boolean) => {
    const fs = order.filter((f) => catalog[f].family === fam)
    setSelected((s) => (on ? [...new Set([...s, ...fs])] : s.filter((f) => !fs.includes(f))))
  }
  const q = query.trim().toLowerCase()
  const matches = (f: string) =>
    !q || f.toLowerCase().includes(q) || catalog[f].label.toLowerCase().includes(q) || catalog[f].description.toLowerCase().includes(q)

  return (
    <div className="db-split">
      <aside className="db-picker" aria-label="Field picker">
        <div className="db-picker__top">
          <input
            type="search"
            placeholder="Search fields…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search fields"
          />
          <label className="db-switch">
            <input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} />
            Overlay x / y / z
          </label>
          <div className="db-picker__actions">
            <button type="button" className="db-btn db-btn--small" onClick={() => setSelected(DEFAULT_SELECTION)}>
              Defaults
            </button>
            <button type="button" className="db-btn db-btn--small" onClick={() => setSelected([])}>
              Clear
            </button>
          </div>
        </div>
        {MECH_FAMILIES.map((fam) => {
          const fs = order.filter((f) => catalog[f].family === fam && matches(f))
          if (!fs.length) return null
          const all = order.filter((f) => catalog[f].family === fam)
          const on = all.filter((f) => selected.includes(f)).length
          return (
            <fieldset key={fam} className="db-picker__family">
              <legend>
                <label>
                  <input
                    type="checkbox"
                    checked={on === all.length}
                    ref={(el) => {
                      if (el) el.indeterminate = on > 0 && on < all.length
                    }}
                    onChange={(e) => setFamily(fam, e.target.checked)}
                  />
                  {meta?.families[fam]?.label ?? 'Other fields'}
                </label>
                <span className="db-picker__count">
                  {on}/{all.length}
                </span>
              </legend>
              {fs.map((f) => (
                <label key={f} className="db-picker__field" title={catalog[f].description}>
                  <input type="checkbox" checked={selected.includes(f)} onChange={() => toggle(f)} />
                  <span>
                    {catalog[f].label}
                    {presentSet && !presentSet.has(f) && <em className="db-picker__absent"> · not in last 24 h</em>}
                    <small>{catalog[f].description}</small>
                  </span>
                </label>
              ))}
            </fieldset>
          )
        })}
      </aside>

      <div className="db-grid">
        {charts.length === 0 && <div className="db-notice">Pick fields on the left to chart them.</div>}
        {charts.map((c) => (
          <MechChart key={c.key} spec={c} metaOf={metaOf} />
        ))}
      </div>
    </div>
  )
}

function MechChart({ spec, metaOf }: { spec: ChartSpec; metaOf: (f: string) => FieldMeta | undefined }) {
  const s = useSeries('mech', spec.fields)
  const csv = useCsv()
  const empty = !s.loading && !s.error && !hasAnyPoints(s.data)
  return (
    <Panel
      title={spec.title}
      subtitle={spec.unit ? `Unit: ${spec.unit}` : 'Dimensionless'}
      badges={spec.fields.includes('vibration') ? <Badge kind="derived" /> : undefined}
      loading={s.loading}
      refreshing={s.refreshing}
      error={s.error}
      onRetry={s.reload}
      empty={empty}
      onCsv={s.data ? () => csv(spec.key.replace(/[^a-z0-9]+/gi, '_'), s.data!, spec.fields) : undefined}
      table={s.data ? () => <SeriesTable series={s.data!} fields={spec.fields} meta={metaOf} /> : undefined}
    >
      {s.data && (
        <TimeChart
          series={s.data}
          fields={spec.fields}
          colors={spec.colors}
          meta={metaOf}
          labels={spec.labels}
          yLabel={spec.unit || undefined}
        />
      )}
    </Panel>
  )
}

/**
 * Group the selection into charts that each share one unit and one family,
 * at most 8 series each. Colours are assigned by entity (axis, or the field's
 * fixed position among its chart's candidates), never by selection order.
 */
function buildCharts(
  selected: string[],
  catalog: Record<string, FieldMeta>,
  order: string[],
  overlay: boolean,
  families: Record<string, { label: string }>,
): ChartSpec[] {
  const groups = new Map<string, ChartSpec>()
  const keyOf = (f: string): { key: string; title: string; labels?: string } => {
    const m = catalog[f]
    const famLabel = families[m.family]?.label ?? 'Other fields'
    if (m.derived) return { key: `derived|${f}`, title: m.label }
    if (m.axis && (m.family === 'accel_time' || m.family === 'accel_bands')) {
      const stat = f.replace(`accel_${m.axis}_`, '')
      if (overlay) {
        const statLabel = m.label.replace(/^[XYZ] /, '')
        return { key: `${m.family}|stat:${stat}`, title: `${statLabel} · x / y / z`, labels: m.axis }
      }
      return { key: `${m.family}|axis:${m.axis}|${m.unit}`, title: `${famLabel} · ${m.axis.toUpperCase()} axis` }
    }
    return { key: `${m.family}|${m.unit}`, title: famLabel }
  }
  for (const f of order) {
    if (!selected.includes(f) || !catalog[f]) continue
    const { key, title, labels } = keyOf(f)
    const m = catalog[f]
    const g = groups.get(key) ?? { key, title, unit: m.unit, family: m.family, fields: [], colors: {}, labels: undefined }
    g.fields.push(f)
    if (labels) g.labels = { ...(g.labels ?? {}), [f]: `${labels.toUpperCase()} axis` }
    groups.set(key, g)
  }
  const charts: ChartSpec[] = []
  for (const g of groups.values()) {
    const candidates = order.filter((f) => keyOf(f).key === g.key)
    for (const f of g.fields) {
      const m = catalog[f]
      g.colors[f] = g.key.includes('|stat:') && m.axis ? AXIS_COLORS[m.axis] : SERIES_COLORS[candidates.indexOf(f) % SERIES_COLORS.length]
    }
    // split anything over the per-chart limit
    for (let i = 0; i < g.fields.length; i += MAX_PER_CHART) {
      const part = g.fields.slice(i, i + MAX_PER_CHART)
      charts.push({ ...g, key: `${g.key}#${i}`, fields: part, title: i ? `${g.title} (cont.)` : g.title })
    }
  }
  const famIndex = (fam: string) => {
    const i = MECH_FAMILIES.indexOf(fam)
    return i === -1 ? MECH_FAMILIES.length : i
  }
  return charts.sort((a, b) => famIndex(a.family) - famIndex(b.family))
}
