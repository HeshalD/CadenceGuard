import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import Logo from '../../components/Logo'
import { useAuth } from './context'
import { PORTAL_LIST, PORTALS } from './portals'
import type { Role } from './types'
import './auth.css'

const SIGN_IN_PATHS = new Set<string>(['/login', ...PORTAL_LIST.map((p) => p.path)])

/** Only follow in-site paths after signing in, never an address someone put in a link. */
function safeDestination(from: unknown): string {
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//')) return '/dashboard'
  const path = from.split(/[?#]/)[0]
  return SIGN_IN_PATHS.has(path) ? '/dashboard' : from
}

/** One sign-in page per role (/user, /operator, /admin). The server admits only that role here. */
export default function Login({ role }: { role: Role }) {
  const portal = PORTALS[role]
  const { status, signIn } = useAuth()
  const location = useLocation()
  const state = (location.state ?? {}) as { from?: string; message?: string }
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (status === 'authenticated') return <Navigate to={safeDestination(state.from)} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await signIn(email, password, role)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in.')
      setPassword('')
      setBusy(false)
    }
  }

  return (
    <div className="au-center">
      <form className="au-card" onSubmit={submit} noValidate>
        <div className="au-brand">
          <Logo size={44} stroke={9} />
          <span>CadenceGuard</span>
        </div>
        <div>
          <span className="au-chip">{portal.name} access</span>
        </div>
        <h1 className="au-title">Sign in</h1>
        <p className="au-sub">{portal.blurb}</p>

        {state.message && (
          <div className="au-note" role="status">
            {state.message}
          </div>
        )}
        {error && (
          <div className="au-error" role="alert">
            {error}
          </div>
        )}

        <label className="au-field">
          <span>Email</span>
          <input
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoFocus
          />
        </label>
        <label className="au-field">
          <span>Password</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>

        <button className="au-btn" type="submit" disabled={busy || !email || !password}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>

        <p className="au-foot">
          Accounts are created by an administrator. <Link to="/">Back to home</Link>
        </p>
        <p className="au-switch">
          Other sign-in pages:{' '}
          {PORTAL_LIST.filter((p) => p.role !== role).map((p, i) => (
            <span key={p.role}>
              {i > 0 && ' · '}
              <Link to={p.path} state={location.state}>
                {p.name}
              </Link>
            </span>
          ))}
        </p>
      </form>
    </div>
  )
}
