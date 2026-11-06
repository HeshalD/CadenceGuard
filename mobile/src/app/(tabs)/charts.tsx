import { useLocalSearchParams } from 'expo-router'
import { useState } from 'react'
import { Pressable, ScrollView, View } from 'react-native'
import { api } from '../../lib/api'
import { F } from '../../lib/fonts'
import { agoMs, formatValue, RANGES, SENSOR_VIEWS } from '../../lib/sensors'
import { useResource } from '../../lib/useResource'
import { Eyebrow, Icon, INK, MUTE, RULE, Rise, Tag, type IconName } from '../../ui/brand'
import { Empty, ErrorView, Loading, Screen } from '../../ui/components'
import LineChart from '../../ui/LineChart'
import { Text } from '../../ui/Text'
import { WaterWord } from '../../ui/landing/WaterWord'

const GROUPS = [
  { code: 'A1', title: 'Mechanical', measurement: 'mech' },
  { code: 'A2', title: 'Water quality', measurement: 'water' },
] as const

export default function Charts() {
  const params = useLocalSearchParams<{ pump?: string; sensor?: string }>()
  const pumps = useResource(() => api.pumps(), 'pumps')
  const [chosenPump, setChosenPump] = useState<string | null>(null)
  const [sensorKey, setSensorKey] = useState<string | null>(null)
  const [range, setRange] = useState<(typeof RANGES)[number]['key']>('-1h')

  const active = (pumps.data ?? []).filter((p) => p.is_active)
  // A link from a pump or a sensor tile preselects; otherwise the first pump and sensor.
  const pumpCode = chosenPump ?? params.pump ?? active[0]?.pump_id ?? ''
  const pump = active.find((p) => p.pump_id === pumpCode)
  const sensor = SENSOR_VIEWS.find((s) => s.key === (sensorKey ?? params.sensor)) ?? SENSOR_VIEWS[4]

  const series = useResource(
    () => api.series(sensor.measurement, pumpCode, sensor.field, range),
    `series:${pumpCode}:${sensor.field}:${range}`,
    pumpCode ? 60_000 : null,
  )
  const points = series.data?.series[sensor.field] ?? []
  const values = points.map((p) => p.v).filter(Number.isFinite)
  const last = values.length ? values[values.length - 1] : null
  const first = values.length ? values[0] : null
  const avg = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null
  const change = first !== null && last !== null && first !== 0 ? ((last - first) / Math.abs(first)) * 100 : null
  const trend: { icon: IconName; word: string } =
    change === null || Math.abs(change) < 2 ? { icon: 'flat', word: 'Steady' } : change > 0 ? { icon: 'up', word: 'Rising' } : { icon: 'down', word: 'Falling' }

  return (
    <Screen resource={series} water>
      <View style={{ gap: 10, marginTop: 8 }}>
        <Eyebrow>{pump ? `Charts · ${pump.name}` : 'Charts'}</Eyebrow>
        <View>
          <Text style={{ fontFamily: F.it, fontSize: 60, lineHeight: 72, marginBottom: -16, paddingRight: 8, letterSpacing: -1, color: INK }}>Read the</Text>
          <WaterWord text="flow." size={60} />
        </View>
        <Text style={{ fontSize: 16, lineHeight: 24, color: '#2b2b2a' }}>Every reading from the pump room, over time.</Text>
      </View>

      {/* which pump */}
      {active.length > 0 ? (
        <View style={{ gap: 8 }}>
          <Eyebrow>Pump</Eyebrow>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -20 }} contentContainerStyle={{ gap: 10, paddingHorizontal: 20, paddingVertical: 2 }}>
            {active.map((p) => {
              const on = p.pump_id === pumpCode
              return (
                <Pressable
                  key={p.id}
                  onPress={() => setChosenPump(p.pump_id)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  style={({ pressed }) => ({
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: 10,
                    borderWidth: 2,
                    borderColor: INK,
                    borderRadius: 18,
                    paddingHorizontal: 14,
                    paddingVertical: 10,
                    backgroundColor: on ? INK : '#fff',
                    opacity: pressed ? 0.7 : 1,
                  })}
                >
                  <Icon name="pump" size={24} color={on ? '#fff' : INK} />
                  <View>
                    <Text style={{ fontFamily: F.it, fontSize: 19, lineHeight: 25, color: on ? '#fff' : INK }}>{p.name}</Text>
                    <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.6, color: on ? 'rgba(255,255,255,0.7)' : MUTE }}>{p.pump_id.toUpperCase()}</Text>
                  </View>
                </Pressable>
              )
            })}
          </ScrollView>
        </View>
      ) : null}

      {/* which sensor, grouped like the website's A1 and A2 */}
      {GROUPS.map((g) => (
        <View key={g.code} style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <Tag solid>{g.code}</Tag>
            <Eyebrow>{g.title}</Eyebrow>
          </View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -20 }} contentContainerStyle={{ gap: 8, paddingHorizontal: 20, paddingVertical: 2 }}>
            {SENSOR_VIEWS.filter((s) => s.measurement === g.measurement).map((s) => {
              const on = s.key === sensor.key
              return (
                <Pressable
                  key={s.key}
                  onPress={() => setSensorKey(s.key)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  style={({ pressed }) => ({
                    borderWidth: 1.5,
                    borderColor: INK,
                    borderRadius: 999,
                    paddingHorizontal: 16,
                    paddingVertical: 8,
                    backgroundColor: on ? INK : '#fff',
                    opacity: pressed ? 0.7 : 1,
                  })}
                >
                  <Text style={{ fontFamily: F.cond, fontSize: 13, letterSpacing: 1.8, color: on ? '#fff' : INK }}>{s.label.toUpperCase()}</Text>
                </Pressable>
              )
            })}
          </ScrollView>
        </View>
      ))}

      {/* how far back */}
      <View style={{ flexDirection: 'row', borderWidth: 2, borderColor: INK, borderRadius: 999, padding: 4, backgroundColor: '#fff' }}>
        {RANGES.map((r) => {
          const on = r.key === range
          return (
            <Pressable
              key={r.key}
              onPress={() => setRange(r.key)}
              accessibilityRole="button"
              accessibilityState={{ selected: on }}
              style={{ flex: 1, height: 40, borderRadius: 999, backgroundColor: on ? INK : 'transparent', alignItems: 'center', justifyContent: 'center' }}
            >
              <Text style={{ fontFamily: F.cond, fontSize: 13, letterSpacing: 1.8, color: on ? '#fff' : INK }}>{r.label.toUpperCase()}</Text>
            </Pressable>
          )
        })}
      </View>

      {!pumpCode && !pumps.loading ? <Empty icon="pump">Register a pump on the website to see charts.</Empty> : null}
      <ErrorView resource={series} />

      {pumpCode ? (
        <Rise key={`${pumpCode}:${sensor.key}`} index={0}>
          <View style={{ backgroundColor: '#fff', borderWidth: 2, borderColor: INK, borderRadius: 22, padding: 16, gap: 10 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
              <Text style={{ fontFamily: F.it, fontSize: 24, lineHeight: 32, color: INK }}>{sensor.label}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <Icon name="pulse" size={18} />
                <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.8, color: INK }}>{series.fetchedAt ? `UPDATED ${agoMs(series.fetchedAt).toUpperCase()}` : 'LOADING'}</Text>
              </View>
            </View>

            <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8 }}>
              <Text style={{ fontFamily: F.it, fontSize: 58, lineHeight: 72, color: INK }}>{formatValue(last)}</Text>
              <Text style={{ fontFamily: F.cond, fontSize: 14, letterSpacing: 2, color: MUTE }}>{sensor.unit.toUpperCase()}</Text>
            </View>
            {values.length > 1 ? (
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1.5, borderColor: INK, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 4 }}>
                  <Icon name={trend.icon} size={16} />
                  <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.8, color: INK }}>
                    {trend.word.toUpperCase()}
                    {change !== null && Math.abs(change) >= 2 ? ` ${change > 0 ? '+' : ''}${change.toFixed(1)}%` : ''}
                  </Text>
                </View>
                <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>SINCE {RANGES.find((r) => r.key === range)?.label.toUpperCase()} AGO</Text>
              </View>
            ) : null}

            <View style={{ borderTopWidth: 1, borderTopColor: RULE, marginTop: 4, paddingTop: 12 }}>
              {series.loading && !series.data ? <Loading /> : <LineChart points={points} unit={sensor.unit} />}
            </View>
            <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.6, color: MUTE, textAlign: 'center' }}>TOUCH THE CHART TO READ A VALUE</Text>
          </View>
        </Rise>
      ) : null}

      {values.length > 0 ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
          {(
            [
              ['Latest', last, 'pulse'],
              ['Average', avg, 'drop'],
              ['Highest', Math.max(...values), 'up'],
              ['Lowest', Math.min(...values), 'down'],
            ] as const
          ).map(([label, v, icon], i) => (
            <Rise key={label} index={i + 1} style={{ width: '47.5%', flexGrow: 1 }}>
              <View style={{ backgroundColor: '#fff', borderWidth: 2, borderColor: INK, borderRadius: 18, padding: 14, gap: 2 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <Icon name={icon} size={18} />
                  <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 2, color: MUTE }}>{label.toUpperCase()}</Text>
                </View>
                <Text style={{ fontFamily: F.it, fontSize: 34, lineHeight: 46, color: INK }}>{formatValue(v)}</Text>
                <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.6, color: MUTE }}>{sensor.unit.toUpperCase()}</Text>
              </View>
            </Rise>
          ))}
        </View>
      ) : null}
    </Screen>
  )
}
