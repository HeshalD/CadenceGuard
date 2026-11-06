/**
 * The one place that talks to the server.
 *
 * - The refresh token lives in the phone's secure storage (Keychain / Keystore); the short-lived access
 *   token only in memory.
 * - A 401 triggers one refresh (shared by concurrent calls) and a retry. If the refresh itself is refused the
 *   session is over and `onSessionLost` tells the UI to show the sign-in screen. A refresh that fails because
 *   the phone is offline does NOT sign anyone out.
 * - GETs are cached on the phone so screens can show the last known data without a connection. Caches are
 *   per user and wiped on sign-out.
 */
import AsyncStorage from '@react-native-async-storage/async-storage'
import * as SecureStore from 'expo-secure-store'
import { API_URL } from './config'
import type { SessionResponse, User } from './types'

const REFRESH_KEY = 'cg_refresh_token'
const CACHE_PREFIX = 'cg_cache:'
const USER_KEY = 'cg_last_user'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** The phone cannot reach the server at all (no signal, server down), as opposed to the server saying no. */
export class OfflineError extends Error {
  constructor() {
    super('Cannot reach the CadenceGuard server.')
  }
}

let accessToken: string | null = null
let cacheScope = 'anon'
let onSessionLost: (() => void) | null = null
let refreshing: Promise<SessionResponse | null> | null = null

export function setSessionLostHandler(fn: () => void) {
  onSessionLost = fn
}

export function setCacheScope(userId: string | null) {
  cacheScope = userId ?? 'anon'
}

export async function readStoredRefreshToken(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(REFRESH_KEY)
  } catch {
    return null
  }
}

async function storeRefreshToken(token: string | null) {
  if (token) await SecureStore.setItemAsync(REFRESH_KEY, token)
  else await SecureStore.deleteItemAsync(REFRESH_KEY)
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json()
    const d = body?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) return d.map((e) => e?.msg).filter(Boolean).join('; ')
  } catch {
    /* not JSON */
  }
  return `${res.status} ${res.statusText}`.trim()
}

async function rawFetch(path: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(`${API_URL}${path}`, init)
  } catch {
    throw new OfflineError()
  }
}

const JSON_HEADERS = { 'Content-Type': 'application/json', Accept: 'application/json' }

export function applySession(s: SessionResponse) {
  accessToken = s.access_token
  setCacheScope(s.user.id)
  // Remembered so the app can open offline (the cache is per user, so it needs to know whose).
  void AsyncStorage.setItem(USER_KEY, JSON.stringify(s.user)).catch(() => undefined)
}

export async function readStoredUser(): Promise<User | null> {
  try {
    const raw = await AsyncStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as User) : null
  } catch {
    return null
  }
}

export async function signInRequest(email: string, password: string, deviceName: string): Promise<SessionResponse> {
  const res = await rawFetch('/api/v1/auth/login', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ email, password, client: 'mobile', device_name: deviceName }),
  })
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  const s = (await res.json()) as SessionResponse
  if (!s.refresh_token) throw new ApiError(500, 'The server did not return a phone session.')
  await storeRefreshToken(s.refresh_token)
  applySession(s)
  return s
}

/**
 * Exchange the stored refresh token for a new session. Returns null when there is no session (never signed in,
 * or the server refused the token). Throws OfflineError when the phone just cannot reach the server.
 */
export function refreshSession(): Promise<SessionResponse | null> {
  if (refreshing) return refreshing
  refreshing = (async () => {
    const token = await readStoredRefreshToken()
    if (!token) return null
    const res = await rawFetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ refresh_token: token }),
    })
    if (res.status === 401 || res.status === 422) {
      await storeRefreshToken(null)
      accessToken = null
      return null
    }
    if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
    const s = (await res.json()) as SessionResponse
    // Tokens rotate: the new one must be saved before anything else can use the old one.
    if (s.refresh_token) await storeRefreshToken(s.refresh_token)
    applySession(s)
    return s
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

export async function signOutRequest(pushToken: string | null) {
  const token = await readStoredRefreshToken()
  try {
    await rawFetch('/api/v1/auth/logout', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ refresh_token: token ?? undefined, push_token: pushToken ?? undefined }),
    })
  } catch {
    /* offline: the local sign-out below still happens; the server session expires on its own */
  }
  await storeRefreshToken(null)
  accessToken = null
  await clearCache()
  await AsyncStorage.removeItem(USER_KEY).catch(() => undefined)
  setCacheScope(null)
}

async function authed(path: string, init: RequestInit): Promise<Response> {
  const withAuth = (): RequestInit => ({
    ...init,
    headers: { Accept: 'application/json', ...(init.headers ?? {}), ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
  })
  let res = await rawFetch(path, withAuth())
  if (res.status === 401) {
    const renewed = await refreshSession() // throws OfflineError if the phone is offline
    if (!renewed) {
      onSessionLost?.()
      throw new ApiError(401, 'Your session has ended. Sign in again.')
    }
    res = await rawFetch(path, withAuth())
  }
  return res
}

export async function send<T>(path: string, method: 'POST' | 'PATCH' | 'DELETE', data?: unknown): Promise<T> {
  const res = await authed(path, {
    method,
    headers: data === undefined ? {} : JSON_HEADERS,
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  return (res.status === 204 ? undefined : await res.json()) as T
}

// ---------------------------------------------------------------- cached reads

interface CacheEntry<T> {
  data: T
  etag: string | null
  at: number
}

export interface Fetched<T> {
  data: T
  /** True when the server could not be reached and this is the last copy saved on the phone. */
  stale: boolean
  /** When the data was last confirmed by the server (ms since epoch). */
  fetchedAt: number
}

const cacheKey = (path: string) => `${CACHE_PREFIX}${cacheScope}:${path}`

async function readCache<T>(path: string): Promise<CacheEntry<T> | null> {
  try {
    const raw = await AsyncStorage.getItem(cacheKey(path))
    return raw ? (JSON.parse(raw) as CacheEntry<T>) : null
  } catch {
    return null
  }
}

export async function peek<T>(path: string): Promise<Fetched<T> | null> {
  const c = await readCache<T>(path)
  return c ? { data: c.data, stale: true, fetchedAt: c.at } : null
}

export async function get<T>(path: string): Promise<Fetched<T>> {
  const cached = await readCache<T>(path)
  let res: Response
  try {
    res = await authed(path, { method: 'GET', headers: cached?.etag ? { 'If-None-Match': cached.etag } : {} })
  } catch (e) {
    if (e instanceof OfflineError && cached) return { data: cached.data, stale: true, fetchedAt: cached.at }
    throw e
  }
  if (res.status === 304 && cached) {
    const entry = { ...cached, at: Date.now() }
    void AsyncStorage.setItem(cacheKey(path), JSON.stringify(entry)).catch(() => undefined)
    return { data: cached.data, stale: false, fetchedAt: entry.at }
  }
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  const data = (await res.json()) as T
  const entry: CacheEntry<T> = { data, etag: res.headers.get('etag'), at: Date.now() }
  void AsyncStorage.setItem(cacheKey(path), JSON.stringify(entry)).catch(() => undefined)
  return { data, stale: false, fetchedAt: entry.at }
}

export async function clearCache() {
  try {
    const keys = (await AsyncStorage.getAllKeys()).filter((k) => k.startsWith(CACHE_PREFIX))
    if (keys.length) await AsyncStorage.multiRemove(keys)
  } catch {
    /* best effort */
  }
}
