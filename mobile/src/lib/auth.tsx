import * as Device from 'expo-device'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  ApiError,
  OfflineError,
  readStoredRefreshToken,
  readStoredUser,
  refreshSession,
  setCacheScope,
  setSessionLostHandler,
  signInRequest,
  signOutRequest,
} from './http'
import { enablePush, type PushState } from './push'
import type { Role, User } from './types'

const RANK: Record<Role, number> = { viewer: 0, operator: 1, admin: 2 }

type Status = 'loading' | 'signedOut' | 'signedIn'

interface AuthState {
  status: Status
  user: User | null
  /** Why the app could not check the stored session (offline); the cached screens still work. */
  offline: boolean
  push: PushState | null
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  hasRole: (min: Role) => boolean
  retryPush: () => Promise<void>
}

const Ctx = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth outside AuthProvider')
  return v
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>('loading')
  const [user, setUser] = useState<User | null>(null)
  const [offline, setOffline] = useState(false)
  const [push, setPush] = useState<PushState | null>(null)
  const pushToken = useRef<string | null>(null)

  const startPush = useCallback(async () => {
    const state = await enablePush()
    if (state.kind === 'ready') pushToken.current = state.token
    setPush(state)
  }, [])

  useEffect(() => {
    setSessionLostHandler(() => {
      setUser(null)
      setStatus('signedOut')
    })
    let live = true
    ;(async () => {
      if (!(await readStoredRefreshToken())) {
        if (live) setStatus('signedOut')
        return
      }
      try {
        const s = await refreshSession()
        if (!live) return
        if (s) {
          setUser(s.user)
          setStatus('signedIn')
          void startPush()
        } else setStatus('signedOut')
      } catch (e) {
        if (!live) return
        if (e instanceof OfflineError) {
          // No connection: trust the stored session so the saved data can still be read. The first
          // request that works renews it (or ends it, if the server says it has expired).
          const saved = await readStoredUser()
          if (saved) setCacheScope(saved.id)
          setUser(saved)
          setOffline(true)
          setStatus(saved ? 'signedIn' : 'signedOut')
        } else setStatus('signedOut')
      }
    })()
    return () => {
      live = false
    }
  }, [startPush])

  const signIn = useCallback(
    async (email: string, password: string) => {
      const device = Device.deviceName || Device.modelName || 'Phone'
      const s = await signInRequest(email.trim(), password, device)
      setUser(s.user)
      setOffline(false)
      setStatus('signedIn')
      void startPush()
    },
    [startPush],
  )

  const signOut = useCallback(async () => {
    await signOutRequest(pushToken.current)
    pushToken.current = null
    setPush(null)
    setUser(null)
    setStatus('signedOut')
  }, [])

  const value = useMemo<AuthState>(
    () => ({
      status,
      user,
      offline,
      push,
      signIn,
      signOut,
      hasRole: (min) => !!user && RANK[user.role] >= RANK[min],
      retryPush: startPush,
    }),
    [status, user, offline, push, signIn, signOut, startPush],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export { ApiError }
