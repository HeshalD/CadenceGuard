import { useRouter } from 'expo-router'
import { View } from 'react-native'
import { Text } from '../ui/Text'
import { api } from '../lib/api'
import { ago } from '../lib/sensors'
import { useResource } from '../lib/useResource'
import { Button, Card, Dot, Empty, ErrorView, Loading, Screen, styles } from '../ui/components'
import { colors, severityColor } from '../ui/theme'

export default function Notifications() {
  const router = useRouter()
  const list = useResource(() => api.notifications(), 'notifications')
  const items = list.data ?? []
  const unread = items.some((n) => !n.read_at)

  return (
    <Screen resource={list} padTop={false}>
      {unread ? (
        <Button
          title="Mark all read"
          kind="ghost"
          onPress={() => {
            void api.markAllRead().then(list.refresh, () => undefined)
          }}
        />
      ) : null}
      <ErrorView resource={list} />
      {list.loading && !list.data ? <Loading /> : null}
      {items.map((n) => (
        <Card
          key={n.id}
          style={n.read_at ? undefined : { backgroundColor: '#fafaf7' }}
          onPress={() => {
            if (!n.read_at) void api.markRead([n.id]).then(list.refresh, () => undefined)
            router.push({ pathname: '/alert/[id]', params: { id: n.alert.id } })
          }}
        >
          <View style={styles.row}>
            <Dot color={n.event === 'resolved' ? colors.good : severityColor(n.alert.severity)} />
            <Text style={{ flex: 1, fontSize: 15, color: colors.ink }}>
              {n.event === 'resolved' ? 'Resolved: ' : ''}
              {n.alert.title}
            </Text>
            {!n.read_at ? <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.ink }} /> : null}
          </View>
          <Text style={styles.mute}>{ago(n.created_at)}</Text>
        </Card>
      ))}
      {!list.loading && !list.error && items.length === 0 ? <Empty>Nothing yet. You will see alerts here.</Empty> : null}
    </Screen>
  )
}
