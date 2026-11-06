import { useLocalSearchParams, useRouter } from 'expo-router'
import { View } from 'react-native'
import { Text } from '../../ui/Text'
import { api } from '../../lib/api'
import { formatValue, SENSOR_VIEWS } from '../../lib/sensors'
import type { LatestOut, PumpSensorHealth } from '../../lib/types'
import { useResource } from '../../lib/useResource'
import { AlertRow } from '../../ui/AlertRow'
import { Button, Card, Dot, ErrorView, H2, Loading, Screen, Title, styles } from '../../ui/components'
import { colors, severityColor } from '../../ui/theme'

function liveValue(latest: LatestOut | null, key: string): { text: string; age: number | null } | null {
  const view = SENSOR_VIEWS.find((s) => s.key === key)
  if (!view || !latest) return null
  if (view.derived) {
    const d = latest.derived?.[view.field]
    return d && d.value !== null ? { text: `${formatValue(d.value)} ${view.unit}`, age: d.age_s } : null
  }
  for (const node of Object.values(latest.nodes)) {
    const v = node.fields[view.field]
    if (v && typeof v.value === 'number') return { text: `${formatValue(v.value)} ${view.unit}`, age: v.age_s }
  }
  return null
}

export default function PumpDetail() {
  const { id } = useLocalSearchParams<{ id: string }>()
  const router = useRouter()
  const detail = useResource<{ health: PumpSensorHealth; latest: LatestOut | null }>(async () => {
    const h = await api.sensors(id)
    // Live values are a bonus: a hiccup there must not hide the health tiles.
    const l = await api.latest(h.data.pump_code).catch(() => null)
    return { data: { health: h.data, latest: l?.data ?? null }, stale: h.stale || (l?.stale ?? false), fetchedAt: h.fetchedAt }
  }, `pump:${id}`)
  const d = detail.data

  return (
    <Screen resource={detail} padTop={false}>
      <ErrorView resource={detail} />
      {!d && !detail.error ? <Loading /> : null}
      {d ? (
        <>
          <Title sub={d.health.pump_code}>{d.health.pump_name}</Title>
          {!d.health.engine.alive ? (
            <Text style={{ color: colors.badInk, backgroundColor: colors.badBg, padding: 10, borderRadius: 8 }}>
              The alert engine is not reporting, so these tiles may look fine only because nothing is checking them.
            </Text>
          ) : null}
          <H2>Sensors</H2>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
            {d.health.sensors.map((s) => {
              const live = liveValue(d.latest, s.key)
              return (
                <Card
                  key={s.key}
                  accent={severityColor(s.status)}
                  style={{ width: '48%', flexGrow: 1 }}
                  onPress={() => router.push({ pathname: '/charts', params: { pump: d.health.pump_code, sensor: s.key } })}
                >
                  <View style={styles.row}>
                    <Dot color={severityColor(s.status)} />
                    <Text style={{ fontSize: 15, color: colors.ink, flex: 1 }}>{s.label}</Text>
                  </View>
                  <Text style={{ fontSize: 20, color: colors.ink }}>{live ? live.text : '–'}</Text>
                  {s.alerts[0] ? (
                    <Text style={{ color: colors.badInk, fontSize: 12 }} numberOfLines={3}>
                      {s.alerts[0].message}
                    </Text>
                  ) : (
                    <Text style={styles.mute}>Working</Text>
                  )}
                </Card>
              )
            })}
          </View>
          {d.health.other_alerts.length > 0 ? (
            <>
              <H2>Other alerts</H2>
              {d.health.other_alerts.map((a) => (
                <AlertRow key={a.id} a={a} />
              ))}
            </>
          ) : null}
          <Button title="Charts" kind="ghost" onPress={() => router.push({ pathname: '/charts', params: { pump: d.health.pump_code } })} />
        </>
      ) : null}
    </Screen>
  )
}
