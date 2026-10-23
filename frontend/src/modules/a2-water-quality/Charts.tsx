import { useDashboard } from '../../dashboard/context'
import { api } from '../../dashboard/api/client'
import type { LatestOut, SeriesOut } from '../../dashboard/api/types'
import { useApi } from '../../dashboard/api/useApi'
import { FlagLegend, FlagStrip, SeriesTable, TimeChart } from '../../dashboard/components/charts'
import { Badge, Panel } from '../../dashboard/components/ui'
import { useCsv, useSeries } from '../../dashboard/hooks'
import { SERIES_COLORS, hasAnyPoints } from '../../dashboard/lib/data'

const SENSORS: { key: string; title: string; calibrated: string; raw: string | null }[] = [
  { key: 'ph', title: 'pH', calibrated: 'ph', raw: 'ph_mv' },
  { key: 'turbidity', title: 'Turbidity', calibrated: 'turbidity_ntu', raw: 'turbidity_mv' },
  { key: 'tds', title: 'Total dissolved solids', calibrated: 'tds_ppm', raw: 'tds_mv' },
  { key: 'conductivity', title: 'Conductivity', calibrated: 'conductivity', raw: null },
  { key: 'flow', title: 'Flow', calibrated: 'flow_lpm', raw: 'flow_pulses' },
]
const FLAG_SENSORS = [
  ['ph', 'pH'],
  ['turbidity', 'Turbidity'],
  ['tds', 'TDS'],
  ['flow', 'Flow'],
] as const
const FLAGS = FLAG_SENSORS.flatMap(([s]) => [`${s}_valid`, `${s}_calibrated`])

export default function Water() {
  const { pumpId, tick } = useDashboard()
  const cal = useSeries('water', SENSORS.map((s) => s.calibrated))
  const raw = useSeries('water', SENSORS.flatMap((s) => (s.raw ? [s.raw] : [])))
  const flags = useSeries('water', FLAGS)
  const latest = useApi<LatestOut>(pumpId ? `latest:${pumpId}` : null, (s) => api.latest(pumpId!, s), tick)
  const calRev = latest.data?.nodes.a2?.fields.cal_rev?.value

  return (
    <div className="db-page">
      <p className="db-lede">
        Calibrated values are charted when the node reports them. Until a sensor is calibrated its raw
        voltage is shown instead, marked <Badge kind="uncal" />.
        {calRev !== undefined && (
          <>
            {' '}
            Calibration revision on the node: <strong>{String(calRev)}</strong>
          </>
        )}
      </p>
      <div className="db-grid db-grid--two">
        {SENSORS.map((s) => (
          <SensorChart key={s.key} sensor={s} cal={cal} raw={raw} />
        ))}
      </div>

      <Panel
        title="Validity & calibration timeline"
        subtitle="Each window shows whether the node marked the reading valid / calibrated"
        loading={flags.loading}
        refreshing={flags.refreshing}
        error={flags.error}
        onRetry={flags.reload}
        empty={!flags.loading && !flags.error && !hasAnyPoints(flags.data)}
        emptyText="No validity flags reported in this range"
        className="db-panel--wide"
      >
        {flags.data && (
          <div className="db-strips">
            {FLAG_SENSORS.map(([s, label]) => (
              <div key={s} className="db-strips__sensor">
                <h4>{label}</h4>
                <FlagStrip
                  label="valid"
                  points={flags.data!.series[`${s}_valid`] ?? []}
                  windowS={flags.data!.window_s}
                  start={flags.data!.start}
                  stop={flags.data!.stop}
                  trueLabel="valid"
                  falseLabel="invalid"
                />
                <FlagStrip
                  label="calibrated"
                  points={flags.data!.series[`${s}_calibrated`] ?? []}
                  windowS={flags.data!.window_s}
                  start={flags.data!.start}
                  stop={flags.data!.stop}
                  trueLabel="calibrated"
                  falseLabel="uncalibrated"
                />
              </div>
            ))}
            <FlagLegend />
          </div>
        )}
      </Panel>
    </div>
  )
}

function SensorChart({
  sensor,
  cal,
  raw,
}: {
  sensor: (typeof SENSORS)[number]
  cal: ReturnType<typeof useSeries>
  raw: ReturnType<typeof useSeries>
}) {
  const { fieldMeta } = useDashboard()
  const csv = useCsv()
  const calOk = (cal.data?.series[sensor.calibrated]?.length ?? 0) > 0
  const useRaw = !calOk && !!sensor.raw && (raw.data?.series[sensor.raw]?.length ?? 0) > 0
  const state = calOk ? cal : useRaw ? raw : cal
  const field = useRaw ? sensor.raw! : sensor.calibrated
  const m = fieldMeta(field)
  const data: SeriesOut | undefined = state.data
  const isConductivity = sensor.key === 'conductivity'

  const badges = (
    <>
      {isConductivity && <Badge kind="derived" title="Derived from TDS: conductivity = TDS ÷ 0.65" />}
      {useRaw && <Badge kind="uncal" />}
    </>
  )
  const waiting = cal.loading || (!calOk && raw.loading)
  return (
    <Panel
      title={useRaw ? `${sensor.title} · raw` : sensor.title}
      subtitle={
        isConductivity ? 'µS/cm · derived from TDS' : m ? `${m.label} · ${m.unit}` : undefined
      }
      badges={badges}
      loading={waiting}
      refreshing={state.refreshing}
      error={state.error}
      onRetry={state.reload}
      empty={!waiting && !state.error && !calOk && !useRaw}
      emptyText={
        isConductivity
          ? 'No data in this range — conductivity needs calibrated TDS'
          : 'No data in this range'
      }
      onCsv={data ? () => csv(field, data, [field]) : undefined}
      table={data ? () => <SeriesTable series={data} fields={[field]} meta={fieldMeta} /> : undefined}
    >
      {data && (
        <TimeChart
          series={data}
          fields={[field]}
          colors={{ [field]: SERIES_COLORS[0] }}
          meta={fieldMeta}
          yLabel={isConductivity ? 'µS/cm' : m?.unit}
          height={200}
        />
      )}
    </Panel>
  )
}
