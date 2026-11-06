import { useLocalSearchParams, useRouter } from 'expo-router'
import { useState } from 'react'
import { Alert as Dialog, View } from 'react-native'
import { Text } from '../../ui/Text'
import { useAuth } from '../../lib/auth'
import { api } from '../../lib/api'
import { when } from '../../lib/format'
import { useResource } from '../../lib/useResource'
import { Button, Card, ErrorView, Loading, Pill, Screen, styles } from '../../ui/components'
import { colors, severityColor } from '../../ui/theme'

function Row({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12 }}>
      <Text style={styles.mute}>{label}</Text>
      <Text style={[styles.body, { flexShrink: 1, textAlign: 'right' }]}>{value}</Text>
    </View>
  )
}

export default function AlertDetail() {
  const { id } = useLocalSearchParams<{ id: string }>()
  const router = useRouter()
  const { hasRole } = useAuth()
  const alert = useResource(() => api.alert(id), `alert:${id}`, 15_000)
  const [busy, setBusy] = useState<'ack' | 'resolve' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const a = alert.data

  async function act(kind: 'ack' | 'resolve') {
    setBusy(kind)
    setError(null)
    try {
      await (kind === 'ack' ? api.acknowledge(id) : api.resolve(id))
      alert.refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work.')
    } finally {
      setBusy(null)
    }
  }

  function confirmResolve() {
    Dialog.alert(
      'Resolve this alert?',
      'This closes it. If the problem is still there, a new alert is raised on the next check. To say you are on it without closing it, use Acknowledge.',
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Resolve', style: 'destructive', onPress: () => void act('resolve') },
      ],
    )
  }

  return (
    <Screen resource={alert} padTop={false}>
      <ErrorView resource={alert} />
      {!a && !alert.error ? <Loading /> : null}
      {a ? (
        <>
          <Card accent={severityColor(a.severity)}>
            <View style={styles.row}>
              <Pill severity={a.severity} />
              <Text style={styles.mute}>{a.status}</Text>
            </View>
            <Text style={{ fontSize: 20, color: colors.ink }}>{a.title}</Text>
            <Text style={styles.body}>{a.message}</Text>
          </Card>
          <Card>
            {a.pump_name ? <Row label="Pump" value={`${a.pump_name} (${a.pump_code})`} /> : null}
            <Row label="Opened" value={when(a.opened_at)} />
            {a.status !== 'resolved' ? <Row label="Last seen" value={when(a.last_seen_at)} /> : null}
            {a.occurrences > 1 && a.status !== 'resolved' ? <Row label="Checked" value={`${a.occurrences} times`} /> : null}
            {a.acknowledged_at ? <Row label="Acknowledged" value={`${a.acknowledged_by ?? 'someone'}, ${when(a.acknowledged_at)}`} /> : null}
            {a.resolved_at ? (
              <Row label="Resolved" value={`${a.resolved_reason === 'auto' ? 'automatically' : `by ${a.resolved_by ?? 'someone'}`}, ${when(a.resolved_at)}`} />
            ) : null}
          </Card>
          {error ? (
            <Text style={{ color: colors.badInk, backgroundColor: colors.badBg, padding: 10, borderRadius: 8 }}>{error}</Text>
          ) : null}
          {hasRole('operator') && a.status !== 'resolved' ? (
            <View style={{ gap: 10 }}>
              {a.status === 'open' ? <Button title="Acknowledge" onPress={() => void act('ack')} busy={busy === 'ack'} /> : null}
              <Button title="Resolve" kind="ghost" onPress={confirmResolve} busy={busy === 'resolve'} />
            </View>
          ) : null}
          {a.pump_id ? (
            <Button
              title="Open pump"
              kind="ghost"
              onPress={() => router.push({ pathname: '/pump/[id]', params: { id: a.pump_id as string } })}
            />
          ) : null}
        </>
      ) : null}
    </Screen>
  )
}
