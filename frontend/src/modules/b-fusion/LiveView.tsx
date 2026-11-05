import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useApi } from '../../dashboard/api/useApi'
import { FlagStrip, FlagLegend } from '../../dashboard/components/charts'
import { Empty, ErrorBox, Panel, Spinner } from '../../dashboard/components/ui'
import { useDashboard } from '../../dashboard/context'
import { downloadText, formatTime } from '../../dashboard/lib/data'
import { fusionApi, type TableOut, type WindowOut } from './api'
import { IndexTrend, LagChart, RainChart, SensorMultiples } from './FusionCharts'
import {
  SENSOR_LABELS,
  SENSOR_UNITS,
  bools,
  crossCorr,
  gridLength,
  labelOf,
  level,
  numbers,
  std,
  type LagPoint,
} from './lib'
import './fusion.css'

const UNAVAILABLE = 'unavailable (not calibrated)'
const RAIN_SENSORS = ['turbidity', 'conductivity', 'tds']
const DEFAULT_INSPECT = ['pH', 'vibration', 'temperature']
const CAUSAL_SERIES: Record<string, string> = {
  turbidity: 'Turbidity',
  conductivity: 'Conductivity',
  tds: 'TDS',
  water_aggression_index: 'Water Aggression Index',
  pump_stress_index: 'Pump Stress Index (control)',
}
const FLAGS = [
  { field: 'wai_available', label: 'WAI available', short: 'WAI' },
  { field: 'psi_available', label: 'PSI available', short: 'PSI' },
  { field: 'calibrated_inputs', label: 'Calibrated inputs', short: 'Calibrated' },
  { field: 'baseline_available', label: 'Real baseline', short: 'Baseline' },
  { field: 'weather_available', label: 'Weather', short: 'Weather' },
]
const TABS = [
  { id: 'pipeline', label: 'Pipeline' },
  { id: 'indices', label: 'Indices' },
  { id: 'rain', label: 'Rain and water quality' },
  { id: 'causal', label: 'Causal preview' },
  { id: 'table', label: 'Feature table' },
] as const
type TabId = (typeof TABS)[number]['id']
const PIPELINE_DIR = 'backend/app/components/b_fusion/pipeline'

const binLabel = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })

/** Every column of the window as CSV. Missing values are empty cells, never 0. */
function windowCsv(w: WindowOut, fields: string[]): string {
  const lines = [['time_utc', ...fields].join(',')]
  w.times.forEach((t, i) => {
    lines.push([new Date(t).toISOString(), ...fields.map((f) => String(w.columns[f]?.[i] ?? ''))].join(','))
  })
  return lines.join('\n') + '\n'
}

function tableCsv(t: TableOut): string {
  const cell = (v: unknown) => (v === undefined ? '' : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v))
  const rows = [...t.rows].reverse()
  return [['time_utc', ...t.columns].join(','), ...rows.map((r) => [r.t, ...t.columns.map((c) => cell(r.values[c]))].join(','))].join('\n') + '\n'
}

export default function LiveView() {
  const { pumpId, tick } = useDashboard()
  const [fv, setFv] = useState<string | undefined>(undefined)
  const [hoursDraft, setHoursDraft] = useState(72)
  const [hours, setHours] = useState(72)
  const [warn, setWarn] = useState(1.0)
  const [alert, setAlert] = useState(2.0)
  const [tab, setTab] = useState<TabId>('pipeline')

  // The slider refetches once it settles, not on every step.
  useEffect(() => {
    const id = setTimeout(() => setHours(hoursDraft), 350)
    return () => clearTimeout(id)
  }, [hoursDraft])

  const win = useApi(
    pumpId ? `bf-window:${pumpId}:${fv ?? ''}:${hours}` : null,
    (s) => fusionApi.window(pumpId!, fv, hours, s),
    tick,
  )
  const w = win.data

  return (
    <div className="db-page">
      <div className="bf-toolbar">
        <label className="bf-control">
          <span>Feature version (fv)</span>
          <select value={fv ?? w?.fv ?? ''} onChange={(e) => setFv(e.target.value || undefined)} disabled={!w?.feature_versions.length}>
            {(w?.feature_versions.length ? w.feature_versions : ['—']).map((v) => (
              <option key={v} value={v === '—' ? '' : v}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="bf-control bf-control--wide">
          <span>
            Time window <em>{hoursDraft} h</em>
          </span>
          <input type="range" min={6} max={168} step={6} value={hoursDraft} onChange={(e) => setHoursDraft(Number(e.target.value))} />
        </label>
        <label className="bf-control">
          <span>Index warning level</span>
          <input type="number" step={0.5} value={warn} onChange={(e) => setWarn(Number(e.target.value))} />
        </label>
        <label className="bf-control">
          <span>Index alert level</span>
          <input type="number" step={0.5} value={alert} onChange={(e) => setAlert(Number(e.target.value))} />
        </label>
        <p className="bf-note">
          Demo thresholds in z-score units, not validated limits. The window ends at the newest bin Component B wrote;
          the top-bar time range doesn’t apply here.
        </p>
      </div>

      {win.loading ? (
        <Spinner label="Loading fused features" />
      ) : win.error && !w ? (
        <ErrorBox error={win.error} onRetry={win.reload} />
      ) : !w || !w.times.length ? (
        <Empty>
          No feature rows for pump <strong>{pumpId}</strong> in the last 30 days. Start the live pipeline from{' '}
          <code>{PIPELINE_DIR}</code>: <code>python streaming\run_pipeline_live.py --write-influx</code>
        </Empty>
      ) : (
        <Body w={w} warn={warn} alert={alert} tab={tab} setTab={setTab} refreshing={win.refreshing} />
      )}
    </div>
  )
}

function Body({
  w,
  warn,
  alert,
  tab,
  setTab,
  refreshing,
}: {
  w: WindowOut
  warn: number
  alert: number
  tab: TabId
  setTab: (t: TabId) => void
  refreshing: boolean
}) {
  const last = w.times.length - 1
  const placeholder = bools(w, 'placeholder_pump_id')[last] === true

  return (
    <>
      {placeholder && (
        <div className="bf-banner" role="alert">
          <strong>Placeholder data, not for baselines.</strong> pump_id is still the placeholder <code>test</code>;
          these rows must never be used for training or to build a baseline.
        </div>
      )}

      <div className="bf-tiles">
        <IndexTile
          w={w}
          field="water_aggression_index"
          reason="needs calibrated pH, turbidity and TDS plus a real baseline"
          warn={warn}
          alert={alert}
        />
        <IndexTile
          w={w}
          field="pump_stress_index"
          reason="needs vibration, temperature and current plus a real baseline"
          warn={warn}
          alert={alert}
        />
        <Tile label="Latest 5-min bin" value={binLabel(w.times[last])} meta={String(new Date(w.times[last]).getFullYear())} />
        <Tile
          label="Rows in window"
          value={w.times.length.toLocaleString()}
          meta={`${binLabel(w.times[0])} to ${binLabel(w.times[last])}`}
        />
      </div>

      <div className="bf-tabs" role="tablist" aria-label="Live view sections">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
        {refreshing && <span className="db-refreshing" title="Refreshing" aria-label="Refreshing" />}
      </div>

      <div role="tabpanel" className="db-page">
        {tab === 'pipeline' && <PipelineTab w={w} />}
        {tab === 'indices' && <IndicesTab w={w} warn={warn} alert={alert} />}
        {tab === 'rain' && <RainTab w={w} />}
        {tab === 'causal' && <CausalTab w={w} />}
        {tab === 'table' && <TableTab w={w} />}
      </div>
    </>
  )
}

// ---- tiles --------------------------------------------------------------------

function Tile({ label, value, meta, children, na }: { label: string; value: string; meta?: ReactNode; children?: ReactNode; na?: boolean }) {
  return (
    <article className={`db-card bf-tile${na ? ' db-card--na' : ''}`}>
      <header className="db-card__head">
        <h3>{label}</h3>
      </header>
      <p className="db-card__value">{value}</p>
      {children}
      {meta && <p className="db-card__meta">{meta}</p>}
    </article>
  )
}

function IndexTile({
  w,
  field,
  reason,
  warn,
  alert,
}: {
  w: WindowOut
  field: string
  reason: string
  warn: number
  alert: number
}) {
  const col = numbers(w, field)
  const last = w.times.length - 1
  const value = col[last] ?? null
  const prev = last > 0 ? (col[last - 1] ?? null) : null
  if (value === null) {
    const why = [reason]
    if (bools(w, 'baseline_available')[last] === false) why.push('no real baseline yet')
    return (
      <Tile label={labelOf(field)} value={UNAVAILABLE} na>
        <p className="db-card__meta">
          <span className="bf-level bf-level--na">n/a</span> {why.join('; ')}
        </p>
      </Tile>
    )
  }
  const lv = level(value, warn, alert)
  const delta = prev === null ? null : value - prev
  return (
    <Tile label={labelOf(field)} value={`${value >= 0 ? '+' : ''}${value.toFixed(2)}`}>
      <p className="db-card__meta">
        <span className={`bf-level bf-level--${lv.toLowerCase()}`}>{lv}</span>
        {delta !== null && (
          // Inverse colouring: a rising stress index is the bad direction.
          <span className={`bf-delta ${delta > 0 ? 'bf-delta--up' : delta < 0 ? 'bf-delta--down' : ''}`}>
            {delta > 0 ? '↑' : delta < 0 ? '↓' : '→'} {`${delta >= 0 ? '+' : ''}${delta.toFixed(2)}`} vs previous bin
          </span>
        )}
      </p>
    </Tile>
  )
}

// ---- tabs ---------------------------------------------------------------------

function PipelineTab({ w }: { w: WindowOut }) {
  const n = w.times.length
  const flags = FLAGS.filter((f) => f.field in w.columns)
  const binMs = w.bin_s * 1000
  return (
    <>
      <Panel
        title="Component B pipeline (live_v2: real InfluxDB 2 data)"
        subtitle="Where the numbers on this page come from"
        className="bf-flow-panel"
      >
        <ol className="bf-flow">
          <li>A1 / A2 sensors</li>
          <li>InfluxDB 2 · pumps</li>
          <li className="bf-flow__me">Component B</li>
          <li>InfluxDB 2 · fused_features</li>
          <li>Component C (ML)</li>
        </ol>
      </Panel>

      <div className="db-grid db-grid--two">
        <Panel title="Availability flags" subtitle="5-minute bins where each flag was true, in this window" empty={!flags.length} emptyText="No flags written in this window">
          <div className="db-table-wrap">
            <table className="db-table">
              <thead>
                <tr>
                  <th>Flag (bins true)</th>
                  <th>In window</th>
                </tr>
              </thead>
              <tbody>
                {flags.map((f) => {
                  const t = bools(w, f.field).filter((v) => v === true).length
                  return (
                    <tr key={f.field}>
                      <td title={f.field}>{f.label}</td>
                      <td>
                        <span className="db-meter" style={{ ['--pct' as string]: `${(t / n) * 100}%` }} />
                        {t.toLocaleString()} / {n.toLocaleString()}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="db-strips bf-strips">
            {flags.map((f) => (
              <FlagStrip
                key={f.field}
                label={f.short}
                points={bools(w, f.field).flatMap((v, i) =>
                  v === null ? [] : [{ t: new Date(Date.parse(w.times[i]) + binMs).toISOString(), v: v ? 1 : 0 }],
                )}
                windowS={w.bin_s}
                start={w.start!}
                stop={w.stop!}
                trueLabel="true"
                falseLabel="false"
              />
            ))}
            <FlagLegend />
          </div>
        </Panel>

        <Panel title="Run details" subtitle="Tags and state of the live pipeline">
          <dl className="bf-dl">
            <dt>Pump</dt>
            <dd>{w.pump_id}</dd>
            <dt>Data source</dt>
            <dd>{w.data_sources.join(', ') || 'not tagged'}</dd>
            <dt>Feature version</dt>
            <dd>
              {w.fv}
              {w.feature_versions.length > 1 && <span className="bf-mute"> · also {w.feature_versions.filter((v) => v !== w.fv).join(', ')}</span>}
            </dd>
            <dt>Newest bin</dt>
            <dd>{formatTime(w.newest)}</dd>
            <dt>Resume point</dt>
            <dd>
              {w.pipeline?.next_start ? (
                <span title={w.pipeline.next_start}>
                  {formatTime(w.pipeline.next_start)} <span className="bf-mute">({w.pipeline.file})</span>
                </span>
              ) : (
                <span className="bf-mute">not available here (pipeline_state_live.json is only read when the pipeline runs on the API’s machine)</span>
              )}
            </dd>
          </dl>
        </Panel>
      </div>
      <p className="bf-note">
        Times are in your local zone. A value that is not available is shown as a gap, never as 0. Current is in raw ADC counts and
        vibration in g. WAI uses TDS (no conductivity sensor) against a real baseline built with build_baseline_from_influx.py.
      </p>
    </>
  )
}

function IndicesTab({ w, warn, alert }: { w: WindowOut; warn: number; alert: number }) {
  const fields = ['water_aggression_index', 'pump_stress_index']
  return (
    <Panel
      title="Water Aggression Index and Pump Stress Index"
      subtitle="z-score units against the real baseline · dotted line = warning, dashed line = alert"
      onCsv={() => downloadText(`cadenceguard_${w.pump_id}_indices_${w.hours}h.csv`, windowCsv(w, fields.filter((f) => f in w.columns)))}
    >
      <IndexTrend w={w} warn={warn} alert={alert} />
      <p className="bf-note">
        WAI combines pH deviation, turbidity and TDS (no conductivity sensor). PSI combines vibration (g), temperature and motor
        current (raw ADC counts). Gaps mean the index is unavailable.
      </p>
    </Panel>
  )
}

function RainTab({ w }: { w: WindowOut }) {
  const options = Object.keys(SENSOR_LABELS).filter((f) => f in w.columns)
  const [chosen, setChosen] = useState<string[]>(() => DEFAULT_INSPECT.filter((f) => options.includes(f)))
  const toggle = (f: string) => setChosen((c) => (c.includes(f) ? c.filter((x) => x !== f) : [...options.filter((o) => o === f || c.includes(o))]))
  return (
    <>
      <Panel title="Rainfall and water quality" subtitle="Daily rainfall (right axis) against turbidity, conductivity and TDS (left axis)">
        <RainChart w={w} sensors={RAIN_SENSORS} />
      </Panel>
      <Panel title="Sensors to inspect" subtitle="Pick any fused sensor to chart it on its own axis" empty={!options.length} emptyText="No sensor values in this window">
        <div className="bf-pills" role="group" aria-label="Sensors to inspect">
          {options.map((f) => (
            <button key={f} type="button" className="db-btn db-btn--small" aria-pressed={chosen.includes(f)} onClick={() => toggle(f)}>
              {SENSOR_LABELS[f]}
            </button>
          ))}
        </div>
        {chosen.length > 0 ? <SensorMultiples w={w} fields={chosen} units={SENSOR_UNITS} /> : <Empty>Pick at least one sensor.</Empty>}
      </Panel>
    </>
  )
}

function CausalTab({ w }: { w: WindowOut }) {
  const rain = numbers(w, 'rainfall_mm')
  const rainStd = std(rain)
  const ready = rain.some((v) => v !== null) && rainStd !== null && rainStd > 0 && gridLength(w) >= 288
  const curves = useMemo(() => {
    const out: Record<string, LagPoint[]> = {}
    if (!ready) return out
    for (const f of Object.keys(CAUSAL_SERIES)) {
      const s = std(numbers(w, f))
      if (!(f in w.columns) || s === null || s === 0) continue
      const cc = crossCorr(w, f)
      if (cc.length) out[f] = cc
    }
    return out
  }, [w, ready])

  if (!ready) {
    return (
      <Panel title="Does rainfall lead the other signals?">
        <Empty>
          This window needs rainfall variation and at least one day of data. Widen the window or pick days that include a rain
          event.
        </Empty>
      </Panel>
    )
  }
  const summary = Object.entries(curves).map(([f, cc]) => {
    const best = cc.reduce((a, b) => (Math.abs(b.corr) > Math.abs(a.corr) ? b : a))
    return { f, lag: best.lag_h, corr: best.corr }
  })
  return (
    <Panel
      title="Does rainfall lead the other signals?"
      subtitle="Correlation between rainfall now and each series up to 72 h later"
      empty={!summary.length}
      emptyText="None of the series varies in this window."
    >
      <LagChart curves={curves} nameOf={(f) => CAUSAL_SERIES[f] ?? labelOf(f)} />
      <div className="db-table-wrap">
        <table className="db-table">
          <thead>
            <tr>
              <th>Series</th>
              <th>Strongest lag</th>
              <th>Correlation</th>
            </tr>
          </thead>
          <tbody>
            {summary.map((s) => (
              <tr key={s.f}>
                <td>{CAUSAL_SERIES[s.f]}</td>
                <td>{s.lag.toFixed(0)} h</td>
                <td>{`${s.corr >= 0 ? '+' : ''}${s.corr.toFixed(2)}`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="bf-note">
        Preview computed on the loaded window only. The Pump Stress Index is the control: mechanical data does not depend on rainfall
        yet, so it should show no clear relationship. Full-year Granger causality results come from causal_analysis.py.
      </p>
    </Panel>
  )
}

function TableTab({ w }: { w: WindowOut }) {
  const { tick } = useDashboard()
  const table = useApi(
    `bf-table:${w.pump_id}:${w.fv}:${w.hours}`,
    (s) => fusionApi.table(w.pump_id, w.fv ?? undefined, w.hours, 30, s),
    tick,
  )
  const t = table.data
  // Oldest first, like the Streamlit view's df.tail(30).
  const rows = useMemo(() => (t ? [...t.rows].reverse() : []), [t])
  const fmt = (v: boolean | number | string | undefined) =>
    v === undefined ? null : typeof v === 'number' ? String(Number.isInteger(v) ? v : Number(v.toFixed(3))) : String(v)
  return (
    <Panel
      title={t ? `Latest rows (${t.columns.length} columns)` : 'Latest rows'}
      subtitle="The newest 30 bins with every field Component B wrote"
      loading={table.loading}
      refreshing={table.refreshing}
      error={table.error}
      onRetry={table.reload}
      empty={!!t && !t.rows.length}
      onCsv={t ? () => downloadText(`cadenceguard_${w.pump_id}_fused_features_${w.fv}.csv`, tableCsv(t)) : undefined}
    >
      {t && (
        <div className="db-table-wrap bf-wide-table">
          <table className="db-table">
            <thead>
              <tr>
                <th>Time</th>
                {t.columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.t}>
                  <td title={r.t}>{formatTime(r.t)}</td>
                  {t.columns.map((c) => {
                    const v = fmt(r.values[c])
                    return (
                      <td key={c} className={v === null ? 'db-na' : undefined}>
                        {v ?? 'n/a'}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
