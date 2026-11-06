import { tokenStore } from './tokenStore'
import type { SessionResponse } from './types'

/**
 * Makes every same-origin `/api/` request carry the access token, and recovers from an expired one.
 *
 * It wraps `window.fetch` once, so code that calls `fetch('/api/...')` (the dashboard and each
 * component's module) needs no changes and future modules are covered automatically. On a 401 it
 * refreshes the session once (single-flight, shared by all concurrent requests) and retries the request.
 * If the refresh fails the session is over and `onSessionLost` is called.
 */

const SKIP = new Set(['/api/v1/auth/login', '/api/v1/auth/refresh', '/api/v1/auth/logout'])

let installed = false
let nativeFetch: typeof window.fetch = (...args) => window.fetch(...args)
let inflight: Promise<SessionResponse | null> | null = null

function pathOf(input: RequestInfo | URL): string | null {
  try {
    const raw = input instanceof Request ? input.url : String(input)
    const url = new URL(raw, window.location.origin)
    return url.origin === window.location.origin ? url.pathname : null
  } catch {
    return null
  }
}

function isProtectedApiCall(input: RequestInfo | URL): boolean {
  const path = pathOf(input)
  return path !== null && path.startsWith('/api/') && !SKIP.has(path)
}

type FetchArgs = [RequestInfo | URL, RequestInit | undefined]

function withToken(input: RequestInfo | URL, init: RequestInit | undefined, token: string | null): FetchArgs {
  if (!token) return [input, init]
  const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
  if (!headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`)
  return [input, { ...init, headers }]
}

/** Exchange the refresh cookie for a new access token. Resolves to null when there is no valid session. */
export function refreshSession(): Promise<SessionResponse | null> {
  if (!inflight) {
    inflight = (async () => {
      try {
        const res = await nativeFetch('/api/v1/auth/refresh', {
          method: 'POST',
          headers: { Accept: 'application/json' },
        })
        if (!res.ok) {
          tokenStore.set(null)
          return null
        }
        const session = (await res.json()) as SessionResponse
        tokenStore.set(session.access_token)
        return session
      } catch {
        return null // a network hiccup is not a dead session; the next request simply tries again
      }
    })().finally(() => {
      inflight = null
    })
  }
  return inflight
}

let sessionLost: () => void = () => {}

export function installAuthFetch(onSessionLost: () => void): void {
  sessionLost = onSessionLost
  if (installed) return
  installed = true
  nativeFetch = window.fetch.bind(window)

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    if (!isProtectedApiCall(input)) return nativeFetch(input, init)

    // A Request body can only be read once, so keep a clone for the possible retry.
    const retryInput = input instanceof Request ? input.clone() : input
    const first = await nativeFetch(...withToken(input, init, tokenStore.get()))
    if (first.status !== 401) return first

    const session = await refreshSession()
    if (!session) {
      sessionLost()
      return first
    }
    return nativeFetch(...withToken(retryInput, init, session.access_token))
  }
}
