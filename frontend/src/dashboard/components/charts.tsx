import { useMemo } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { FieldMeta, Point, RateBin, SeriesOut } from '../api/types'
import { formatTime, formatValue, tickFormatter, toChartRows, type ChartRow } from '../lib/data'

const INK = '#0b0b0b'
const MUTED = '#6b6a66'
const GRID = '#ecebe7'

/** Indexes of points with no neighbour on either side: drawn as dots, since a line needs two. */
function isolatedIndexes(rows: ChartRow[], field: string): Set<number> {
  const out = new Set<number>()
  rows.forEach((r, i) => {
    if (r[field] === null) return
    const prev = i > 0 ? rows[i - 1][field] : null
    const next = i < rows.length - 1 ? rows[i + 1][field] : null
    if (prev === null && next === null) out.add(i)
  })
  return out
}

interface DotProps {
  cx?: number
  cy?: number
  index?: number
}

function isolatedDot(isolated: Set<number>, color: string) {
  return (props: DotProps) => {
    const { cx, cy, index } = props
    if (index === undefined || !isolated.has(index) || cx === undefined || cy === undefined) {
      return <g key={`d${index}`} />
    }
    return <circle key={`d${index}`} cx={cx} cy={cy} r={3} fill={color} stroke="#fff" strokeWidth={1} />
  }
}

export interface TimeChartProps {
  series: SeriesOut
  fields: string[]
  colors: Record<string, string>
  meta: (f: string) => FieldMeta | undefined
  yLabel?: string
  height?: number
  /** Legend labels; defaults to the field metadata label. */
  labels?: Record<string, string>
}

export function TimeChart({ series, fields, colors, meta, yLabel, height = 240, labels }: TimeChartProps) {
  const rows = useMemo(() => {
    const subset: Record<string, Point[]> = {}
    for (const f of fields) subset[f] = series.series[f] ?? []
    return toChartRows(subset, series.window_s)
  }, [series, fields])
  const start = Date.parse(series.start)
  const stop = Date.parse(series.stop)
  const rangeS = (stop - start) / 1000
  const label = (f: string) => labels?.[f] ?? meta(f)?.label ?? f

  return (
    <div className="db-chart">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis
            dataKey="t"
            type="number"
            scale="time"
            domain={[start, stop]}
            tickFormatter={tickFormatter(rangeS)}
            tick={{ fill: MUTED, fontSize: 11 }}
            stroke={GRID}
            minTickGap={40}
          />
          <YAxis
            tick={{ fill: MUTED, fontSize: 11 }}
            stroke={GRID}
            width={64}
            domain={['auto', 'auto']}
            tickFormatter={(v: number) => formatValue(v)}
            label={
              yLabel
                ? { value: yLabel, angle: -90, position: 'insideLeft', fill: MUTED, fontSize: 11, dy: 30 }
                : undefined
            }
          />
          <Tooltip
            content={(p) => (
              <ChartTooltip active={p.active} payload={p.payload} label={p.label} meta={meta} nameOf={label} colors={colors} />
            )}
            cursor={{ stroke: INK, strokeWidth: 1, strokeDasharray: '3 3' }}
          />
          {fields.map((f) => (
            <Line
              key={f}
              dataKey={f}
              name={label(f)}
              stroke={colors[f] ?? INK}
              strokeWidth={2}
              dot={isolatedDot(isolatedIndexes(rows, f), colors[f] ?? INK)}
              activeDot={{ r: 4, stroke: '#fff', strokeWidth: 2 }}
              connectNulls={false}
              isAnimationActive={false}
              type="linear"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      {fields.length > 1 && (
        <ul className="db-legend">
          {fields.map((f) => (
            <li key={f} title={meta(f)?.description}>
              <span className="db-legend__swatch" style={{ background: colors[f] ?? INK }} />
              {label(f)}
              {(series.series[f]?.length ?? 0) === 0 && <em className="db-legend__none"> · no data</em>}
            </li>
          ))}
        </ul>
      )}
      <p className="db-chart__foot">
        {series.window} averages · gaps are missing data · times in your local zone
      </p>
    </div>
  )
}

function ChartTooltip({
  active,
  payload,
  label: t,
  meta,
  nameOf,
  colors,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ dataKey?: unknown; value?: unknown; payload?: { t?: number } }>
  label?: unknown
  meta: (f: string) => FieldMeta | undefined
  nameOf: (f: string) => string
  colors: Record<string, string>
}) {
  if (!active || !payload?.length) return null
  const time = payload[0]?.payload?.t ?? t
  return (
    <div className="db-tooltip">
      <div className="db-tooltip__time">{formatTime(time as number)}</div>
      {payload.map((p) => {
        const f = String(p.dataKey)
        const m = meta(f)
        return (
          <div key={f} className="db-tooltip__row">
            <span className="db-legend__swatch" style={{ background: colors[f] ?? INK }} />
            <span className="db-tooltip__name">{nameOf(f)}</span>
            <span className="db-tooltip__val">
              {p.value === null || p.value === undefined ? 'n/a' : formatValue(Number(p.value), m?.unit === 'bool' ? '' : m?.unit)}
            </span>
          </div>
        )
      })}
    </div>
  )
}

export function Sparkline({ points, windowS, start, stop }: { points: Point[]; windowS: number; start: string; stop: string }) {
  const rows = useMemo(() => toChartRows({ v: points }, windowS), [points, windowS])
  if (!points.length) return <div className="db-spark db-spark--empty">no data in range</div>
  const iso = isolatedIndexes(rows, 'v')
  return (
    <div className="db-spark" aria-hidden="true">
      <ResponsiveContainer width="100%" height={40}>
        <LineChart data={rows} margin={{ top: 4, right: 2, bottom: 4, left: 2 }}>
          <XAxis dataKey="t" type="number" domain={[Date.parse(start), Date.parse(stop)]} hide />
          <YAxis domain={['auto', 'auto']} hide />
          <Line
            dataKey="v"
            stroke={INK}
            strokeWidth={1.5}
            dot={isolatedDot(iso, INK)}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

const STATUS = { good: '#0ca30c', warning: '#fab219', critical: '#d03b3b', missing: '#e4e3df' }

/**
 * A timeline strip for a boolean flag. Each window is coloured by the fraction
 * of messages where the flag was true; windows without the flag stay grey.
 */
export function FlagStrip({
  label,
  points,
  windowS,
  start,
  stop,
  trueLabel,
  falseLabel,
}: {
  label: string
  points: Point[]
  windowS: number
  start: string
  stop: string
  trueLabel: string
  falseLabel: string
}) {
  const t0 = Date.parse(start)
  const span = Date.parse(stop) - t0
  const x = (t: number) => ((t - t0) / span) * 1000
  return (
    <div className="db-strip">
      <span className="db-strip__label">{label}</span>
      <svg viewBox="0 0 1000 16" preserveAspectRatio="none" role="img" aria-label={`${label} timeline`}>
        <rect x="0" y="0" width="1000" height="16" fill={STATUS.missing} />
        {points.map((p) => {
          const end = Date.parse(p.t)
          const begin = end - windowS * 1000
          const color = p.v >= 0.999 ? STATUS.good : p.v <= 0.001 ? STATUS.critical : STATUS.warning
          const pct = Math.round(p.v * 100)
          return (
            <rect key={p.t} x={x(begin)} y="0" width={Math.max(0.6, x(end) - x(begin))} height="16" fill={color}>
              <title>{`${formatTime(begin)} – ${formatTime(end)}: ${pct}% ${trueLabel}${pct < 100 ? `, ${100 - pct}% ${falseLabel}` : ''}`}</title>
            </rect>
          )
        })}
      </svg>
    </div>
  )
}

export function FlagLegend() {
  return (
    <ul className="db-legend db-legend--status">
      <li><span className="db-legend__swatch" style={{ background: STATUS.good }} />✓ all true</li>
      <li><span className="db-legend__swatch" style={{ background: STATUS.warning }} />◐ mixed</li>
      <li><span className="db-legend__swatch" style={{ background: STATUS.critical }} />✕ false</li>
      <li><span className="db-legend__swatch" style={{ background: STATUS.missing }} />— missing (flag not reported)</li>
    </ul>
  )
}

export function RateChart({ rate, expected, binS, start, stop }: { rate: RateBin[]; expected: number; binS: number; start: string; stop: string }) {
  const rows = useMemo(() => rate.map((b) => ({ t: Date.parse(b.t) + (binS * 1000) / 2, count: b.count })), [rate, binS])
  const rangeS = (Date.parse(stop) - Date.parse(start)) / 1000
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={rows} margin={{ top: 10, right: 12, bottom: 4, left: 4 }} barCategoryGap={1}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={[Date.parse(start), Date.parse(stop)]}
          tickFormatter={tickFormatter(rangeS)}
          tick={{ fill: MUTED, fontSize: 11 }}
          stroke={GRID}
          minTickGap={40}
        />
        <YAxis
          tick={{ fill: MUTED, fontSize: 11 }}
          stroke={GRID}
          width={48}
          allowDecimals={false}
          label={{ value: 'messages', angle: -90, position: 'insideLeft', fill: MUTED, fontSize: 11, dy: 30 }}
        />
        <Tooltip
          cursor={{ fill: 'rgba(11,11,11,0.05)' }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <div className="db-tooltip">
                <div className="db-tooltip__time">{formatTime(Number(payload[0].payload.t) - (binS * 1000) / 2)}</div>
                <div className="db-tooltip__row">
                  {payload[0].value} of {expected.toFixed(0)} expected
                </div>
              </div>
            ) : null
          }
        />
        <ReferenceLine y={expected} stroke={INK} strokeDasharray="4 4" label={{ value: 'expected', position: 'insideTopRight', fill: MUTED, fontSize: 11 }} />
        <Bar dataKey="count" fill="#2a78d6" radius={[3, 3, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function SeriesTable({ series, fields, meta }: { series: SeriesOut; fields: string[]; meta: (f: string) => FieldMeta | undefined }) {
  const rows = useMemo(() => {
    const subset: Record<string, Point[]> = {}
    for (const f of fields) subset[f] = series.series[f] ?? []
    return toChartRows(subset, series.window_s)
      .filter((r) => fields.some((f) => r[f] !== null))
      .reverse()
      .slice(0, 300)
  }, [series, fields])
  return (
    <table className="db-table">
      <thead>
        <tr>
          <th>Time</th>
          {fields.map((f) => (
            <th key={f} title={meta(f)?.description}>
              {meta(f)?.label ?? f}
              {meta(f)?.unit && meta(f)?.unit !== 'bool' ? ` (${meta(f)!.unit})` : ''}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.t}>
            <td>{formatTime(r.t)}</td>
            {fields.map((f) => (
              <td key={f} className={r[f] === null ? 'db-na' : undefined}>
                {r[f] === null ? 'n/a' : formatValue(r[f] as number)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
