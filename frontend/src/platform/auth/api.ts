import { tokenStore } from './tokenStore'
import type { AuthUser, Role, SessionResponse } from './types'

/** A readable message from a FastAPI error body (string detail, or a list of validation errors). */
export async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json()
    const d = body?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d))
      return d
        .map((e) => (typeof e?.msg === 'string' ? e.msg.replace(/^Value error, /, '') : ''))
        .filter(Boolean)
        .join('; ')
  } catch {
    /* not JSON */
  }
  return `${res.status} ${res.statusText}`.trim()
}

export class AuthApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new AuthApiError(res.status, await errorMessage(res))
  return (await res.json()) as T
}

async function ok(res: Response): Promise<void> {
  if (!res.ok) throw new AuthApiError(res.status, await errorMessage(res))
}

const JSON_HEADERS = { 'Content-Type': 'application/json', Accept: 'application/json' }

export async function login(email: string, password: string, portal?: Role): Promise<SessionResponse> {
  let res: Response
  try {
    res = await fetch('/api/v1/auth/login', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ email, password, portal }),
    })
  } catch {
    throw new AuthApiError(0, 'Cannot reach the CadenceGuard server.')
  }
  const session = await json<SessionResponse>(res)
  tokenStore.set(session.access_token)
  return session
}

export async function logout(): Promise<void> {
  try {
    await fetch('/api/v1/auth/logout', { method: 'POST' })
  } finally {
    tokenStore.set(null)
  }
}

export async function changePassword(current_password: string, new_password: string): Promise<void> {
  await ok(
    await fetch('/api/v1/auth/change-password', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ current_password, new_password }),
    }),
  )
}

// ---- user administration (admin only) ----

export const usersApi = {
  list: async (): Promise<AuthUser[]> =>
    json(await fetch('/api/v1/users', { headers: { Accept: 'application/json' } })),
  create: async (u: { email: string; full_name: string; password: string; role: Role }): Promise<AuthUser> =>
    json(await fetch('/api/v1/users', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(u) })),
  update: async (id: string, patch: { full_name?: string; role?: Role; is_active?: boolean }): Promise<AuthUser> =>
    json(
      await fetch(`/api/v1/users/${id}`, { method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(patch) }),
    ),
  setPassword: async (id: string, new_password: string): Promise<void> =>
    ok(
      await fetch(`/api/v1/users/${id}/password`, {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ new_password }),
      }),
    ),
}
