import { useRouter } from 'expo-router'
import { Alert as Dialog, Linking, Pressable, View } from 'react-native'
import { Text } from '../../ui/Text'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { API_URL, APP_VERSION } from '../../lib/config'
import { useResource } from '../../lib/useResource'
import { Icon } from '../../ui/brand'
import { Button, Card, H2, Screen, Title, styles } from '../../ui/components'
import { colors } from '../../ui/theme'

function Item({ title, sub, badge, onPress }: { title: string; sub?: string; badge?: number; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [{ paddingVertical: 12, opacity: pressed ? 0.6 : 1 }]}>
      <View style={styles.row}>
        <View style={{ flex: 1 }}>
          <Text style={{ fontSize: 16, color: colors.ink }}>{title}</Text>
          {sub ? <Text style={styles.mute}>{sub}</Text> : null}
        </View>
        {badge ? (
          <View style={{ backgroundColor: colors.bad, borderRadius: 10, minWidth: 20, paddingHorizontal: 6, alignItems: 'center' }}>
            <Text style={{ color: '#fff', fontSize: 12 }}>{badge}</Text>
          </View>
        ) : null}
        <Icon name="chevron" size={18} color={colors.mute} />
      </View>
    </Pressable>
  )
}

function pushText(push: ReturnType<typeof useAuth>['push']): { title: string; sub: string; fix?: 'retry' | 'settings' } {
  if (!push) return { title: 'Push notifications', sub: 'Checking…' }
  switch (push.kind) {
    case 'ready':
      return { title: 'Push notifications are on', sub: 'This phone will be told about alerts.' }
    case 'denied':
      return { title: 'Push notifications are off', sub: 'You turned them off. Allow them in the phone settings.', fix: 'settings' }
    case 'unsupported':
      return { title: 'Push notifications unavailable', sub: push.reason }
    case 'error':
      return { title: 'Push notifications failed to start', sub: push.message, fix: 'retry' }
  }
}

export default function More() {
  const { user, signOut, push, retryPush, offline } = useAuth()
  const router = useRouter()
  const unread = useResource(() => api.unread(), 'unread')
  const p = pushText(push)

  function confirmSignOut() {
    Dialog.alert('Sign out?', 'You will stop receiving alerts on this phone until you sign in again.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign out', style: 'destructive', onPress: () => void signOut() },
    ])
  }

  return (
    <Screen resource={unread}>
      <Title eyebrow="Settings" sub={user?.email}>{user?.full_name ?? 'Account'}</Title>
      {offline ? <Text style={styles.mute}>Offline: showing saved data until the connection returns.</Text> : null}
      <Card style={{ paddingVertical: 4 }}>
        <Text style={[styles.mute, { paddingTop: 8 }]}>Role: {user?.role}</Text>
        <Item title="Notifications" sub="Alerts you were told about" badge={unread.data?.unread} onPress={() => router.push('/notifications')} />
        <Item title="Signed-in devices" sub="See and sign out your phones" onPress={() => router.push('/devices')} />
      </Card>

      <H2>Alerts on this phone</H2>
      <Card>
        <Text style={{ fontSize: 16, color: colors.ink }}>{p.title}</Text>
        <Text style={styles.mute}>{p.sub}</Text>
        {p.fix === 'settings' ? <Button title="Open settings" kind="ghost" onPress={() => void Linking.openSettings()} /> : null}
        {p.fix === 'retry' ? <Button title="Try again" kind="ghost" onPress={() => void retryPush()} /> : null}
      </Card>

      <Button title="Sign out" kind="danger" onPress={confirmSignOut} />
      <Text style={[styles.mute, { textAlign: 'center', marginTop: 8 }]}>
        CadenceGuard {APP_VERSION} · {API_URL.replace('https://', '')}
      </Text>
    </Screen>
  )
}
