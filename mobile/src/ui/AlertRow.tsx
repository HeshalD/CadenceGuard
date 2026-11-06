import { useRouter } from 'expo-router'
import { Text, View } from 'react-native'
import { ago } from '../lib/sensors'
import type { AlertItem } from '../lib/types'
import { Card, Pill, styles } from './components'
import { colors, severityColor } from './theme'

export function AlertRow({ a }: { a: AlertItem }) {
  const router = useRouter()
  const state =
    a.status === 'resolved' ? `Resolved ${ago(a.resolved_at)}` : a.status === 'acknowledged' ? `Acknowledged by ${a.acknowledged_by ?? 'someone'}` : 'Not acknowledged'
  return (
    <Card accent={severityColor(a.severity)} onPress={() => router.push({ pathname: '/alert/[id]', params: { id: a.id } })} style={a.status === 'resolved' ? { opacity: 0.65 } : undefined}>
      <View style={styles.row}>
        <Pill severity={a.severity} />
        <Text style={[styles.mute, { flex: 1, textAlign: 'right' }]}>{ago(a.opened_at)}</Text>
      </View>
      <Text style={{ fontSize: 16, color: colors.ink }}>{a.title}</Text>
      <Text style={styles.body} numberOfLines={2}>
        {a.message}
      </Text>
      <Text style={styles.mute}>{state}</Text>
    </Card>
  )
}
