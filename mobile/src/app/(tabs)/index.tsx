import { useRouter } from 'expo-router'
import { useEffect, useState } from 'react'
import { Text, View } from 'react-native'
import { api } from '../../lib/api'
import { ago } from '../../lib/sensors'
import type { Pump, PumpSensorHealth } from '../../lib/types'
import { useResource } from '../../lib/useResource'
import { Card, Dot, Empty, ErrorView, H2, Loading, Screen, Title, styles } from '../../ui/components'
import { colors, severityColor } from '../../ui/theme'

const WORST = { critical: 3, warning: 2, info: 1, ok: 0 } as const

function worst(h: PumpSensorHealth | undefined) {
  if (!h) return 'ok' as const
  return h.sensors.reduce<'ok' | 'info' | 'warning' | 'critical'>((w, s) => (WORST[s.status] > WORST[w] ? s.status : w), 'ok')
}

function PumpCard({ pump }: { pump: Pump }) {
  const router = useRouter()
  const health = useResource(() => api.sensors(pump.id), `sensors:${pump.id}`)
  const h = health.data
  const status = worst(h)
  const bad = h?.sensors.filter((s) => s.status !== 'ok') ?? []
  return (
    <Card accent={severityColor(status)} onPress={() => router.push({ pathname: '/pump/[id]', params: { id: pump.id } })}>
      <View style={styles.row}>
        <Dot color={severityColor(status)} />
        <Text style={{ fontSize: 18, color: colors.ink, flex: 1 }}>{pump.name}</Text>
        <Text style={styles.mute}>{pump.pump_id}</Text>
      </View>
      {pump.site ? <Text style={styles.mute}>{pump.site}</Text> : null}
      {!h ? (
        <Text style={styles.mute}>{health.error ? 'Could not load sensors.' : 'Loading sensors…'}</Text>
      ) : bad.length === 0 ? (
        <Text style={styles.body}>All {h.sensors.length} sensors working.</Text>
      ) : (
        <Text style={styles.body}>
          {bad.length} of {h.sensors.length} sensors need attention: {bad.map((s) => s.label).join(', ')}.
        </Text>
      )}
      {h && !h.engine.alive ? (
        <Text style={{ color: colors.bad, fontSize: 13 }}>
          The alert engine is not reporting{h.engine.last_beat_at ? ` (last ${ago(h.engine.last_beat_at)})` : ''}.
        </Text>
      ) : null}
    </Card>
  )
}

export default function Home() {
  const pumps = useResource(() => api.pumps(), 'pumps')
  const summary = useResource(() => api.summary(), 'summary')
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const list = (pumps.data ?? []).filter((p) => p.is_active)
  const s = summary.data

  return (
    <Screen resource={pumps}>
      <Title sub="Pump health at a glance">CadenceGuard</Title>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        {(['critical', 'warning', 'info'] as const).map((k) => (
          <Card key={k} style={{ flex: 1, alignItems: 'center', paddingVertical: 10 }}>
            <Text style={{ fontSize: 26, color: k === 'critical' && (s?.critical ?? 0) > 0 ? colors.bad : colors.ink }}>
              {s ? s[k] : '–'}
            </Text>
            <Text style={styles.mute}>{k}</Text>
          </Card>
        ))}
      </View>
      <H2>Pumps</H2>
      <ErrorView resource={pumps} />
      {pumps.loading && !pumps.data ? <Loading /> : null}
      {mounted && !pumps.loading && list.length === 0 && !pumps.error ? (
        <Empty>No active pumps yet. An administrator can register them on the website.</Empty>
      ) : null}
      {list.map((p) => (
        <PumpCard key={p.id} pump={p} />
      ))}
    </Screen>
  )
}
