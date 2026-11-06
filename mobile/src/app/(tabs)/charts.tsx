import { useLocalSearchParams } from 'expo-router'
import { useState } from 'react'
import { Text, View } from 'react-native'
import { api } from '../../lib/api'
import { formatValue, RANGES, SENSOR_VIEWS } from '../../lib/sensors'
import { useResource } from '../../lib/useResource'
import { Card, Chip, ChipRow, Empty, ErrorView, H2, Loading, Screen, Title, styles } from '../../ui/components'
import { colors } from '../../ui/theme'
import LineChart from '../../ui/LineChart'

export default function Charts() {
  const params = useLocalSearchParams<{ pump?: string; sensor?: string }>()
  const pumps = useResource(() => api.pumps(), 'pumps')
  const [chosenPump, setChosenPump] = useState<string | null>(null)
  const [sensorKey, setSensorKey] = useState<string | null>(null)
  const [range, setRange] = useState<(typeof RANGES)[number]['key']>('-1h')

  const active = (pumps.data ?? []).filter((p) => p.is_active)
  // A link from a pump or a sensor tile preselects; otherwise the first pump and sensor.
  const pumpCode = chosenPump ?? params.pump ?? active[0]?.pump_id ?? ''
  const sensor = SENSOR_VIEWS.find((s) => s.key === (sensorKey ?? params.sensor)) ?? SENSOR_VIEWS[4]

  const series = useResource(
    () => api.series(sensor.measurement, pumpCode, sensor.field, range),
    `series:${pumpCode}:${sensor.field}:${range}`,
    pumpCode ? 60_000 : null,
  )
  const points = series.data?.series[sensor.field] ?? []
  const values = points.map((p) => p.v).filter(Number.isFinite)
  const last = points.length ? points[points.length - 1].v : null

  return (
    <Screen resource={series}>
      <Title sub="Readings over time">Charts</Title>
      <ChipRow>
        {active.map((p) => (
          <Chip key={p.id} label={p.name} selected={p.pump_id === pumpCode} onPress={() => setChosenPump(p.pump_id)} />
        ))}
      </ChipRow>
      <ChipRow>
        {SENSOR_VIEWS.map((s) => (
          <Chip key={s.key} label={s.label} selected={s.key === sensor.key} onPress={() => setSensorKey(s.key)} />
        ))}
      </ChipRow>
      <ChipRow>
        {RANGES.map((r) => (
          <Chip key={r.key} label={r.label} selected={r.key === range} onPress={() => setRange(r.key)} />
        ))}
      </ChipRow>

      {!pumpCode && !pumps.loading ? <Empty>Register a pump on the website to see charts.</Empty> : null}
      <ErrorView resource={series} />
      {pumpCode ? (
        <Card>
          <H2>{sensor.label}</H2>
          {series.loading && !series.data ? <Loading /> : <LineChart points={points} unit={sensor.unit} />}
        </Card>
      ) : null}
      {values.length > 0 ? (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          {[
            ['Latest', last],
            ['Lowest', Math.min(...values)],
            ['Highest', Math.max(...values)],
          ].map(([label, v]) => (
            <Card key={label as string} style={{ flex: 1, alignItems: 'center', paddingVertical: 10 }}>
              <Text style={{ fontSize: 18, color: colors.ink }}>{formatValue(v as number)}</Text>
              <Text style={styles.mute}>{label as string}</Text>
            </Card>
          ))}
        </View>
      ) : null}
    </Screen>
  )
}
