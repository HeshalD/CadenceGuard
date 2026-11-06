import { Tabs } from 'expo-router'
import { api } from '../../lib/api'
import { useResource } from '../../lib/useResource'
import { TabBar } from '../../ui/TabBar'

export default function TabsLayout() {
  const summary = useResource(() => api.summary(), 'summary')
  const active = summary.data?.total ?? 0
  return (
    <Tabs
      tabBar={(props) => <TabBar {...props} />}
      screenOptions={{
        headerShown: false,
        animation: 'shift', // screens slide sideways along with the bulb
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Home' }} />
      <Tabs.Screen name="alerts" options={{ title: 'Alerts', tabBarBadge: active > 0 ? active : undefined }} />
      <Tabs.Screen name="charts" options={{ title: 'Charts' }} />
      <Tabs.Screen name="more" options={{ title: 'Settings' }} />
    </Tabs>
  )
}
