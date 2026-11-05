import { useMemo } from 'react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatTime, formatValue, tickFormatter } from '../../dashboard/lib/data'
import type { WindowOut } from './api'
import { FIELD_COLORS, chartRows, labelOf, type LagPoint } from './lib'

const INK = '#0b0b0b'
const MUTED = '#6b6a66'
const GRID = '#ecebe7'
const TICK = { fill: MUTED, fontSize: 11 }

const colorOf = (f: string) => FIELD_COLORS[f] ?? INK

type TipEntry = { dataKey?: unknown; value?: unknown; payload?: Record<string, unknown> }

function Tip({
  active,
  payload,
  title,
  nameOf = labelOf,
}: {
  active?: boolean
  payload?: ReadonlyArray<TipEntry>
  title: (row: Record<string, unknown>) => string
  nameOf?: (f: string) => string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="db-tooltip">
      <div className="db-tooltip__time">{title(payload[0]?.payload ?? {})}</div>
      {payload.map((p) => {
        const f = String(p.dataKey)
        return (
          <div key={f} className="db-tooltip__row">
            <span className="db-legend__swatch" style={{ background: colorOf(f) }} />
            <span className="db-tooltip__name">{nameOf(f)}</span>
            <span className="db-tooltip__val">
              {p.value === null || p.value === undefined ? 'n/a' : formatValue(Number(p.value))}
            </span>
          </div>
        )
      })}
    </div>
  )
}

function Legend({
  fields,
  missing = [],
  nameOf = labelOf,
}: {
  fields: string[]
  missing?: string[]
  nameOf?: (f: string) => string
}) {
  return (
    <ul className="db-legend">
      {fields.map((f) => (
        <li key={f}>
          <span className="db-legend__swatch" style={{ background: colorOf(f) }} />
          {nameOf(f)}
          {missing.includes(f) && <em className="db-legend__none"> · no data</em>}
        </li>
      ))}
    </ul>
  )
}

// Windows here run up to 7 days, so multi-day ticks carry the hour too (the shell's formatter shows the day only).
function windowTicks(rangeS: number): (t: number) => string {
  if (rangeS <= 2 * 86_400) return tickFormatter(rangeS)
  return (t: number) => {
    const d = new Date(t)
    return `${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} ${d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}`
  }
}

function timeAxis(w: WindowOut) {
  const start = Date.parse(w.start!)
  const stop = Date.parse(w.stop!)
  return {
    dataKey: 't',
    type: 'number' as const,
    scale: 'time' as const,
    domain: [start, stop],
    tickFormatter: windowTicks((stop - start) / 1000),
    tick: TICK,
    stroke: GRID,
    minTickGap: 64,
  }
}

const timeTitle = (row: Record<string, unknown>) => formatTime(row.t as number)

const INDEX_FIELDS = ['water_aggression_index', 'pump_stress_index']

/** WAI and PSI over the window with the warning and alert levels. */
export function IndexTrend({ w, warn, alert }: { w: WindowOut; warn: number; alert: number }) {
  const fields = INDEX_FIELDS
  const rows = useMemo(() => chartRows(w, INDEX_FIELDS), [w])
  const missing = fields.filter((f) => !w.columns[f]?.some((v) => typeof v === 'number'))
  return (
    <div className="db-chart">
      <ResponsiveContainer width="100%" height={430}>
        <LineChart data={rows} margin={{ top: 14, right: 12, bottom: 4, left: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis {...timeAxis(w)} />
          <YAxis
            tick={TICK}
            stroke={GRID}
            width={64}
            domain={['auto', 'auto']}
            tickFormatter={(v: number) => formatValue(v)}
            label={{ value: 'index (z-score units)', angle: -90, position: 'insideLeft', fill: MUTED, fontSize: 11, dy: 60 }}
          />
          <Tooltip
            content={(p) => <Tip active={p.active} payload={p.payload as ReadonlyArray<TipEntry>} title={timeTitle} />}
            cursor={{ stroke: INK, strokeWidth: 1, strokeDasharray: '3 3' }}
          />
          {/* extendDomain keeps both levels in view even when the indices stay below them */}
          <ReferenceLine y={warn} ifOverflow="extendDomain" stroke="#8a5a00" strokeDasharray="2 4" label={{ value: 'warning', position: 'insideTopRight', fill: '#8a5a00', fontSize: 11 }} />
          <ReferenceLine y={alert} ifOverflow="extendDomain" stroke="#d03b3b" strokeDasharray="8 4" label={{ value: 'alert', position: 'insideTopRight', fill: '#d03b3b', fontSize: 11 }} />
          {fields.map((f) => (
            <Line key={f} dataKey={f} stroke={colorOf(f)} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} type="linear" />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <Legend fields={fields} missing={missing} />
    </div>
  )
}

/** Daily rainfall (stepped area, right axis) against the water-quality sensors (left axis). */
export function RainChart({ w, sensors }: { w: WindowOut; sensors: string[] }) {
  const fields = useMemo(() => ['rainfall_mm', ...sensors], [sensors])
  const rows = useMemo(() => chartRows(w, fields), [w, fields])
  const missing = fields.filter((f) => !w.columns[f]?.some((v) => typeof v === 'number'))
  return (
    <div className="db-chart">
      <ResponsiveContainer width="100%" height={400}>
        <ComposedChart data={rows} margin={{ top: 8, right: 4, bottom: 4, left: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} yAxisId="left" />
          <XAxis {...timeAxis(w)} />
          <YAxis
            yAxisId="left"
            tick={TICK}
            stroke={GRID}
            width={64}
            domain={['auto', 'auto']}
            tickFormatter={(v: number) => formatValue(v)}
            label={{ value: 'sensor value', angle: -90, position: 'insideLeft', fill: MUTED, fontSize: 11, dy: 40 }}
          />
          <YAxis
            yAxisId="right"
            orientation="right"
            tick={TICK}
            stroke={GRID}
            width={64}
            domain={[0, 'auto']}
            tickFormatter={(v: number) => formatValue(v)}
            label={{ value: 'rainfall (mm/day)', angle: 90, position: 'insideRight', fill: MUTED, fontSize: 11, dy: -50 }}
          />
          <Tooltip
            content={(p) => <Tip active={p.active} payload={p.payload as ReadonlyArray<TipEntry>} title={timeTitle} />}
            cursor={{ stroke: INK, strokeWidth: 1, strokeDasharray: '3 3' }}
          />
          <Area
            yAxisId="right"
            dataKey="rainfall_mm"
            type="stepAfter"
            stroke={colorOf('rainfall_mm')}
            fill={colorOf('rainfall_mm')}
            fillOpacity={0.18}
            strokeOpacity={0.6}
            connectNulls={false}
            isAnimationActive={false}
          />
          {sensors.map((f) => (
            <Line key={f} yAxisId="left" dataKey={f} stroke={colorOf(f)} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} type="linear" />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
      <Legend fields={fields} missing={missing} />
    </div>
  )
}

/** One small chart per chosen sensor, sharing the time axis. */
export function SensorMultiples({ w, fields, units }: { w: WindowOut; fields: string[]; units: Record<string, string> }) {
  return (
    <div className="bf-multiples">
      {fields.map((f) => (
        <SensorChart key={f} w={w} field={f} unit={units[f]} />
      ))}
    </div>
  )
}

function SensorChart({ w, field, unit }: { w: WindowOut; field: string; unit?: string }) {
  const rows = useMemo(() => chartRows(w, [field]), [w, field])
  const has = w.columns[field]?.some((v) => typeof v === 'number')
  return (
    <figure className="bf-multiple">
      <figcaption>
        {labelOf(field)}
        {unit && <span> · {unit}</span>}
        {!has && <em className="db-legend__none"> · no data in window</em>}
      </figcaption>
      <ResponsiveContainer width="100%" height={170}>
        <LineChart data={rows} margin={{ top: 6, right: 12, bottom: 0, left: 4 }} syncId="bf-sensors">
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis {...timeAxis(w)} />
          <YAxis tick={TICK} stroke={GRID} width={64} domain={['auto', 'auto']} tickFormatter={(v: number) => formatValue(v)} />
          <Tooltip
            content={(p) => <Tip active={p.active} payload={p.payload as ReadonlyArray<TipEntry>} title={timeTitle} />}
            cursor={{ stroke: INK, strokeWidth: 1, strokeDasharray: '3 3' }}
          />
          <Line dataKey={field} stroke={INK} strokeWidth={1.5} dot={false} connectNulls={false} isAnimationActive={false} type="linear" />
        </LineChart>
      </ResponsiveContainer>
    </figure>
  )
}

/** Correlation of rainfall with each series at 0-72 h lags. */
export function LagChart({ curves, nameOf }: { curves: Record<string, LagPoint[]>; nameOf: (f: string) => string }) {
  const fields = Object.keys(curves)
  const rows = useMemo(() => {
    const byLag = new Map<number, Record<string, number>>()
    for (const [f, points] of Object.entries(curves)) {
      for (const p of points) {
        const row = byLag.get(p.lag_h) ?? { lag_h: p.lag_h }
        row[f] = p.corr
        byLag.set(p.lag_h, row)
      }
    }
    return [...byLag.values()].sort((a, b) => a.lag_h - b.lag_h)
  }, [curves])
  return (
    <div className="db-chart">
      <ResponsiveContainer width="100%" height={400}>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 18, left: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis
            dataKey="lag_h"
            type="number"
            domain={[0, 72]}
            ticks={[0, 12, 24, 36, 48, 60, 72]}
            tick={TICK}
            stroke={GRID}
            label={{ value: 'lag after rainfall (hours)', position: 'insideBottom', offset: -10, fill: MUTED, fontSize: 11 }}
          />
          <YAxis
            tick={TICK}
            stroke={GRID}
            width={64}
            domain={[-1, 1]}
            ticks={[-1, -0.5, 0, 0.5, 1]}
            label={{ value: 'correlation', angle: -90, position: 'insideLeft', fill: MUTED, fontSize: 11, dy: 30 }}
          />
          <ReferenceLine y={0} stroke="#cfcec9" />
          <Tooltip
            content={(p) => (
              <Tip
                active={p.active}
                payload={p.payload as ReadonlyArray<TipEntry>}
                title={(r) => `${r.lag_h} h after rainfall`}
                nameOf={nameOf}
              />
            )}
            cursor={{ stroke: INK, strokeWidth: 1, strokeDasharray: '3 3' }}
          />
          {fields.map((f) => (
            <Line
              key={f}
              dataKey={f}
              stroke={colorOf(f)}
              strokeWidth={2}
              dot={{ r: 2.5, fill: colorOf(f), strokeWidth: 0 }}
              activeDot={{ r: 4, stroke: '#fff', strokeWidth: 2 }}
              isAnimationActive={false}
              type="linear"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <Legend fields={fields} nameOf={nameOf} />
    </div>
  )
}
