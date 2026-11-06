/**
 * Push notifications through Expo's push service.
 *
 * Needs a development or preview build on a physical Android phone (Expo Go does not receive remote push on
 * Android) with FCM credentials uploaded to Expo. See docs/mobile.md.
 */
import Constants from 'expo-constants'
import * as Device from 'expo-device'
import * as Notifications from 'expo-notifications'
import { Platform } from 'react-native'
import { api } from './api'

/** One Android channel per alert severity, so a critical alert can be loud and an info alert quiet. The server
 * names the channel in each push (channelId). */
export async function setupNotificationChannels() {
  if (Platform.OS !== 'android') return
  const lights = '#FF0B0B0B'
  await Notifications.setNotificationChannelAsync('critical', {
    name: 'Critical alerts',
    importance: Notifications.AndroidImportance.MAX,
    vibrationPattern: [0, 400, 200, 400],
    lightColor: lights,
  })
  await Notifications.setNotificationChannelAsync('warning', {
    name: 'Warnings',
    importance: Notifications.AndroidImportance.HIGH,
    vibrationPattern: [0, 250, 250, 250],
    lightColor: lights,
  })
  await Notifications.setNotificationChannelAsync('info', {
    name: 'Information',
    importance: Notifications.AndroidImportance.DEFAULT,
  })
  await Notifications.setNotificationChannelAsync('default', {
    name: 'General',
    importance: Notifications.AndroidImportance.DEFAULT,
  })
}

/** Show alerts as banners even while the app is open. */
export function installForegroundHandler() {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldPlaySound: true,
      shouldSetBadge: true,
      shouldShowBanner: true,
      shouldShowList: true,
    }),
  })
}

export type PushState =
  | { kind: 'ready'; token: string }
  | { kind: 'denied' } // the person said no (they can change it in system settings)
  | { kind: 'unsupported'; reason: string }
  | { kind: 'error'; message: string }

/** Ask permission, get this phone's Expo push token and hand it to the server. */
export async function enablePush(): Promise<PushState> {
  if (!Device.isDevice) return { kind: 'unsupported', reason: 'Push needs a physical phone, not an emulator.' }
  try {
    let { status } = await Notifications.getPermissionsAsync()
    if (status !== 'granted') {
      status = (await Notifications.requestPermissionsAsync()).status
    }
    if (status !== 'granted') return { kind: 'denied' }

    const projectId: string | undefined =
      Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId
    if (!projectId) {
      return { kind: 'unsupported', reason: 'This build has no EAS project id. Run "eas init" and rebuild.' }
    }
    const token = (await Notifications.getExpoPushTokenAsync({ projectId })).data
    await api.registerDevice(token, Platform.OS === 'ios' ? 'ios' : 'android')
    return { kind: 'ready', token }
  } catch (e) {
    return { kind: 'error', message: e instanceof Error ? e.message : String(e) }
  }
}

/** The alert a tapped notification is about, if it carries one. */
export function alertIdOf(response: Notifications.NotificationResponse | null | undefined): string | null {
  const id = response?.notification.request.content.data?.alertId
  return typeof id === 'string' ? id : null
}
