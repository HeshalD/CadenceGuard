import { Tabs } from 'expo-router'
import { api } from '../../lib/api'
import { useResource } from '../../lib/useResource'
import { colors } from '../../ui/theme'

export default function TabsLayout() {
  const summary = useResource(() => api.summary(), 'summary')
  const active = summary.data?.total ?? 0
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.ink,
        tabBarInactiveTintColor: colors.mute,
        tabBarLabelStyle: { fontSize: 13 },
        tabBarIconStyle: { display: 'none' },
        tabBarStyle: { height: 56, borderTopColor: colors.line },
        tabBarItemStyle: { justifyContent: 'center' },
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Home' }} />
      <Tabs.Screen
        name="alerts"
        options={{ title: 'Alerts', tabBarBadge: active > 0 ? active : undefined, tabBarBadgeStyle: { backgroundColor: colors.bad } }}
      />
      <Tabs.Screen name="charts" options={{ title: 'Charts' }} />
      <Tabs.Screen name="more" options={{ title: 'More' }} />
    </Tabs>
  )
}
