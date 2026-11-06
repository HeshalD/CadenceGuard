import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { login, logout } from './api'
import { AuthCtx, type AuthState, type AuthStatus } from './context'
import { installAuthFetch, refreshSession } from './fetchInterceptor'
import { rememberPortal } from './portals'
import { tokenStore } from './tokenStore'
import { ROLES, type AuthUser, type Role } from './types'

// React StrictMode mounts twice in development; one shared startup check keeps it to a single refresh.
let startup: ReturnType<typeof refreshSession> | null = null

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<AuthUser | null>(null)

  useEffect(() => {
    let live = true
    installAuthFetch(() => {
      // The refresh cookie is gone or revoked: show the sign-in page.
      tokenStore.set(null)
      if (live) {
        setUser(null)
        setStatus('anonymous')
      }
    })
    startup ??= refreshSession()
    startup.then((session) => {
      if (!live) return
      if (session) rememberPortal(session.user.role)
      setUser(session?.user ?? null)
      setStatus(session ? 'authenticated' : 'anonymous')
    })
    return () => {
      live = false
    }
  }, [])

  const signIn = useCallback(async (email: string, password: string, portal?: Role) => {
    const session = await login(email, password, portal)
    rememberPortal(session.user.role)
    setUser(session.user)
    setStatus('authenticated')
  }, [])

  const signOut = useCallback(async () => {
    await logout().catch(() => {})
    setUser(null)
    setStatus('anonymous')
  }, [])

  const hasRole = useCallback(
    (minimum: Role) => (user ? ROLES.indexOf(user.role) >= ROLES.indexOf(minimum) : false),
    [user],
  )

  const value = useMemo<AuthState>(
    () => ({ status, user, signIn, signOut, hasRole }),
    [status, user, signIn, signOut, hasRole],
  )
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>
}
