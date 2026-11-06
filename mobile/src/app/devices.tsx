import { useState } from 'react'
import { Alert as Dialog } from 'react-native'
import { Text } from '../ui/Text'
import { api } from '../lib/api'
import { ago } from '../lib/sensors'
import type { DeviceSession } from '../lib/types'
import { useResource } from '../lib/useResource'
import { Button, Card, Empty, ErrorView, Loading, Screen, styles } from '../ui/components'
import { colors } from '../ui/theme'

export default function Devices() {
  const sessions = useResource(() => api.sessions(), 'sessions')
  const [error, setError] = useState<string | null>(null)

  function confirmEnd(s: DeviceSession) {
    Dialog.alert('Sign this device out?', `${s.device_name ?? 'This device'} will stop receiving alerts and will need to sign in again.`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Sign out',
        style: 'destructive',
        onPress: () => {
          setError(null)
          api.endSession(s.id).then(sessions.refresh, (e) => setError(e instanceof Error ? e.message : 'That did not work.'))
        },
      },
    ])
  }

  return (
    <Screen resource={sessions} padTop={false}>
      <Text style={styles.mute}>Every browser and phone currently signed in to your account. If you lose a phone, sign it out here.</Text>
      {error ? <Text style={{ color: colors.badInk, backgroundColor: colors.badBg, padding: 10, borderRadius: 8 }}>{error}</Text> : null}
      <ErrorView resource={sessions} />
      {sessions.loading && !sessions.data ? <Loading /> : null}
      {(sessions.data ?? []).map((s) => (
        <Card key={s.id}>
          <Text style={{ fontSize: 16, color: colors.ink }}>
            {s.device_name ?? (s.client === 'web' ? 'Web browser' : 'Phone')}
            {s.current ? '  (this device)' : ''}
          </Text>
          <Text style={styles.mute}>
            {s.client === 'web' ? 'Browser' : 'Phone'} · last used {ago(s.last_used_at)}
          </Text>
          {!s.current ? <Button title="Sign out" kind="danger" onPress={() => confirmEnd(s)} /> : null}
        </Card>
      ))}
      {!sessions.loading && !sessions.error && (sessions.data ?? []).length === 0 ? <Empty>No signed-in devices.</Empty> : null}
    </Screen>
  )
}
