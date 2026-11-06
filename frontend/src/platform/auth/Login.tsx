import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import Logo from '../../components/Logo'
import { useAuth } from './context'
import './auth.css'

/** Only follow in-site paths after signing in, never an address someone put in a link. */
function safeDestination(from: unknown): string {
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//') || from.startsWith('/login')) {
    return '/dashboard'
  }
  return from
}

export default function Login() {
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
      await signIn(email, password)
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
        <h1 className="au-title">Sign in</h1>
        <p className="au-sub">Predictive maintenance monitoring for pump stations.</p>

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
      </form>
    </div>
  )
}
