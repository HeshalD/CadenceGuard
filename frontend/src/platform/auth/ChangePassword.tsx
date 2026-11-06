import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { changePassword } from './api'
import { useAuth } from './context'
import PageFrame from './PageFrame'
import { portalPath } from './portals'
import './auth.css'

export default function ChangePassword() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (next !== again) {
      setError('The new passwords do not match.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await changePassword(current, next)
      // The server ended every session, including this one.
      const back = user ? portalPath(user.role) : '/user'
      await signOut()
      navigate(back, { replace: true, state: { message: 'Password changed. Sign in with the new one.' } })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change the password.')
      setBusy(false)
    }
  }

  return (
    <PageFrame title="Change password">
      <form className="au-panel au-form" onSubmit={submit} noValidate>
        <p className="au-sub">
          Use at least 12 characters. A few random words make a strong, memorable password. You will be signed
          out everywhere afterwards.
        </p>
        {error && (
          <div className="au-error" role="alert">
            {error}
          </div>
        )}
        <label className="au-field">
          <span>Current password</span>
          <input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </label>
        <label className="au-field">
          <span>New password</span>
          <input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required minLength={12} />
        </label>
        <label className="au-field">
          <span>Repeat new password</span>
          <input type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required />
        </label>
        <button className="au-btn" type="submit" disabled={busy || !current || !next || !again}>
          {busy ? 'Saving…' : 'Change password'}
        </button>
      </form>
    </PageFrame>
  )
}
