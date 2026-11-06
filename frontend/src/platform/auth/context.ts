import { createContext, useContext } from 'react'
import type { AuthUser, Role } from './types'

export type AuthStatus = 'loading' | 'anonymous' | 'authenticated'

export interface AuthState {
  status: AuthStatus
  user: AuthUser | null
  /** Resolves on success; rejects with an Error whose message is safe to show the user. */
  signIn: (email: string, password: string, portal?: Role) => Promise<void>
  signOut: () => Promise<void>
  hasRole: (minimum: Role) => boolean
}

export const AuthCtx = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const v = useContext(AuthCtx)
  if (!v) throw new Error('useAuth outside AuthProvider')
  return v
}
