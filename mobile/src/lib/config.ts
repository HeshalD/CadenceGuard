import Constants from 'expo-constants'

/** The CadenceGuard server. Change `extra.apiUrl` in app.json to point a build somewhere else. */
export const API_URL: string = (
  (Constants.expoConfig?.extra?.apiUrl as string | undefined) ?? 'https://cadenceguard.duckdns.org'
).replace(/\/+$/, '')

export const APP_VERSION: string = Constants.expoConfig?.version ?? '0.0.0'

/** How often screens re-read the server while they are on screen. */
export const POLL_MS = 30_000
