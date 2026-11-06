import * as Notifications from 'expo-notifications'
import { Stack, useRouter, useSegments } from 'expo-router'
import { StatusBar } from 'expo-status-bar'
import { useEffect, useState } from 'react'
import { View } from 'react-native'
import { SafeAreaProvider } from 'react-native-safe-area-context'
import { AuthProvider, useAuth } from '../lib/auth'
import { alertIdOf, installForegroundHandler, setupNotificationChannels } from '../lib/push'
import { Loading } from '../ui/components'
import { Splash } from '../ui/Splash'

installForegroundHandler()

/** Send people to the sign-in screen when signed out and into the app when signed in; open the alert a tapped
 * notification is about. */
function Gate() {
  const { status } = useAuth()
  const segments = useSegments()
  const router = useRouter()

  useEffect(() => {
    void setupNotificationChannels()
  }, [])

  useEffect(() => {
    if (status === 'loading') return
    const onSignIn = segments[0] === 'sign-in'
    if (status === 'signedOut' && !onSignIn) router.replace('/sign-in')
    if (status === 'signedIn' && onSignIn) router.replace('/')
  }, [status, segments, router])

  // A tap on a notification: open that alert. Also covers the tap that launched the app from closed.
  useEffect(() => {
    if (status !== 'signedIn') return
    const open = (r: Notifications.NotificationResponse | null | undefined) => {
      const id = alertIdOf(r)
      if (id) router.push({ pathname: '/alert/[id]', params: { id } })
    }
    open(Notifications.getLastNotificationResponse())
    const sub = Notifications.addNotificationResponseReceivedListener(open)
    return () => sub.remove()
  }, [status, router])

  if (status === 'loading')
    return (
      <View style={{ flex: 1, justifyContent: 'center', backgroundColor: '#fff' }}>
        <Loading />
      </View>
    )

  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Screen name="sign-in" />
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="alert/[id]" options={{ headerShown: true, title: 'Alert', headerBackTitle: 'Back' }} />
      <Stack.Screen name="pump/[id]" options={{ headerShown: true, title: 'Pump', headerBackTitle: 'Back' }} />
      <Stack.Screen name="notifications" options={{ headerShown: true, title: 'Notifications' }} />
      <Stack.Screen name="devices" options={{ headerShown: true, title: 'Signed-in devices' }} />
    </Stack>
  )
}

export default function RootLayout() {
  // The splash lives in this state, which exists once per launch: it plays when the app is opened from closed
  // and not when it is switched back to from another app.
  const [splash, setSplash] = useState(true)
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <StatusBar style="dark" />
        <Gate />
        {splash && <Splash onDone={() => setSplash(false)} />}
      </AuthProvider>
    </SafeAreaProvider>
  )
}
