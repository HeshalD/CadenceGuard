import { useState } from 'react'
import { Pressable, View } from 'react-native'
import { api } from '../../lib/api'
import { F } from '../../lib/fonts'
import type { Severity } from '../../lib/types'
import { useResource } from '../../lib/useResource'
import { AlertRow } from '../../ui/AlertRow'
import { Eyebrow, Icon, INK, MUTE, RULE, type IconName } from '../../ui/brand'
import { Empty, ErrorView, Loading, Screen } from '../../ui/components'
import { Text } from '../../ui/Text'
import { colors, severityColor } from '../../ui/theme'
import { WaterWord } from '../../ui/landing/WaterWord'

const COUNTS: { key: Severity; label: string; icon: IconName }[] = [
  { key: 'critical', label: 'Critical', icon: 'alert' },
  { key: 'warning', label: 'Warning', icon: 'drop' },
  { key: 'info', label: 'Info', icon: 'info' },
]

export default function Alerts() {
  const [filter, setFilter] = useState<'active' | 'resolved'>('active')
  const alerts = useResource(() => api.alerts(filter), `alerts:${filter}`)
  const summary = useResource(() => api.summary(), 'summary')
  const list = alerts.data ?? []
  const s = summary.data
  const open = s ? s.critical + s.warning + s.info : 0

  return (
    <Screen resource={alerts} water>
      <View style={{ gap: 10, marginTop: 8 }}>
        <Eyebrow>{s ? `Alerts · ${open} open` : 'Alerts'}</Eyebrow>
        <View>
          <Text style={{ fontFamily: F.it, fontSize: 60, lineHeight: 72, marginBottom: -16, paddingRight: 8, letterSpacing: -1, color: INK }}>Hear it</Text>
          <WaterWord text="early." size={60} />
        </View>
        <Text style={{ fontSize: 16, lineHeight: 24, color: '#2b2b2a' }}>Sensor problems and rule alerts, as they happen.</Text>
      </View>

      {/* how many of each, like the numbers on the home page */}
      <View style={{ flexDirection: 'row', borderTopWidth: 1, borderTopColor: RULE, paddingTop: 14 }}>
        {COUNTS.map(({ key, label, icon }) => {
          const n = s?.[key] ?? 0
          return (
            <View key={key} style={{ flex: 1, gap: 2 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <Icon name={icon} size={16} color={n > 0 ? severityColor(key) : MUTE} />
                <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 2, color: MUTE }}>{label.toUpperCase()}</Text>
              </View>
              <Text style={{ fontFamily: F.it, fontSize: 40, lineHeight: 52, color: key === 'critical' && n > 0 ? colors.bad : INK }}>{s ? n : '–'}</Text>
            </View>
          )
        })}
      </View>

      {/* active / resolved */}
      <View style={{ flexDirection: 'row', borderWidth: 2, borderColor: INK, borderRadius: 999, padding: 4, backgroundColor: '#fff' }}>
        {(
          [
            ['active', 'Active', 'bell'],
            ['resolved', 'Resolved', 'check'],
          ] as const
        ).map(([k, label, icon]) => {
          const on = filter === k
          return (
            <Pressable
              key={k}
              onPress={() => setFilter(k)}
              accessibilityRole="button"
              accessibilityState={{ selected: on }}
              style={{ flex: 1, height: 42, borderRadius: 999, backgroundColor: on ? INK : 'transparent', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 }}
            >
              <Icon name={icon} size={18} color={on ? '#fff' : INK} />
              <Text style={{ fontFamily: F.cond, fontSize: 14, letterSpacing: 2, color: on ? '#fff' : INK }}>{label.toUpperCase()}</Text>
            </Pressable>
          )
        })}
      </View>

      <ErrorView resource={alerts} />
      {alerts.loading && !alerts.data ? <Loading /> : null}
      {list.map((a, i) => (
        <AlertRow key={a.id} a={a} index={i} />
      ))}
      {!alerts.loading && !alerts.error && list.length === 0 ? (
        <Empty icon={filter === 'active' ? 'check' : 'bell'}>
          {filter === 'active' ? 'All clear. Every pump is quiet.' : 'Nothing resolved recently.'}
        </Empty>
      ) : null}
    </Screen>
  )
}
