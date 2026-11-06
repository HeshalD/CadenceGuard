import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { usersApi } from './api'
import { useAuth } from './context'
import PageFrame from './PageFrame'
import { ROLES, type AuthUser, type Role } from './types'
import './auth.css'

// No look-alike characters (0/O, 1/l/I), so a password read out or typed from a note is not mistyped.
const ALPHABET = 'abcdefghijkmnpqrstuvwxyzACDEFGHJKLMNPQRSTUVWXYZ23456789'

/** A random password such as `kQ7m-Xp4d-Wn9t-Zc2h` (about 92 bits). */
function generatePassword(): string {
  const bytes = new Uint32Array(16)
  crypto.getRandomValues(bytes)
  const chars = Array.from(bytes, (n) => ALPHABET[n % ALPHABET.length])
  return [0, 4, 8, 12].map((i) => chars.slice(i, i + 4).join('')).join('-')
}

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'never'
}

export default function Users() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState<AuthUser[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [resetFor, setResetFor] = useState<string | null>(null)

  // Bumping `version` reloads the list. The fetch runs inside the effect and sets state only after it
  // resolves, never synchronously.
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    let live = true
    usersApi.list().then(
      (list) => {
        if (!live) return
        setUsers(list)
        setError(null)
      },
      (e: unknown) => {
        if (live) setError(e instanceof Error ? e.message : 'Could not load users.')
      },
    )
    return () => {
      live = false
    }
  }, [version])

  async function act(label: string, run: () => Promise<unknown>) {
    setNotice(null)
    setError(null)
    try {
      await run()
      setNotice(label)
      reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work.')
    }
  }

  return (
    <PageFrame title="Users">
      {error && (
        <div className="au-error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="au-note" role="status">
          {notice}
        </div>
      )}

      <div className="au-toolbar">
        <p className="au-sub">
          Viewers can look at the dashboard. Operators can also act on alerts. Admins also manage users.
        </p>
        <button className="au-btn au-btn--small" type="button" onClick={() => setAdding((v) => !v)}>
          {adding ? 'Cancel' : 'Add user'}
        </button>
      </div>

      {adding && (
        <AddUser
          onDone={(email) => {
            setAdding(false)
            setNotice(`Created ${email}.`)
            reload()
          }}
          onError={setError}
        />
      )}

      <div className="au-tablewrap">
        <table className="au-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Role</th>
              <th>Status</th>
              <th>Last sign-in</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(users ?? []).map((u) => {
              const self = u.id === me?.id
              return (
                <tr key={u.id} className={u.is_active ? '' : 'is-off'}>
                  <td>
                    <strong>{u.full_name}</strong>
                    <span className="au-mute">{u.email}</span>
                  </td>
                  <td>
                    <select
                      value={u.role}
                      disabled={self}
                      title={self ? 'You cannot change your own role' : undefined}
                      onChange={(e) => act(`${u.email} is now ${e.target.value}.`, () => usersApi.update(u.id, { role: e.target.value as Role }))}
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <span className={`au-chip ${u.is_active ? 'au-chip--on' : 'au-chip--off'}`}>
                      {u.is_active ? 'active' : 'deactivated'}
                    </span>
                  </td>
                  <td className="au-mute">{when(u.last_login_at)}</td>
                  <td className="au-actions">
                    {resetFor === u.id ? (
                      <ResetPassword
                        onCancel={() => setResetFor(null)}
                        onSave={(pw) =>
                          act(`Password for ${u.email} changed; they were signed out.`, async () => {
                            await usersApi.setPassword(u.id, pw)
                            setResetFor(null)
                          })
                        }
                      />
                    ) : (
                      <>
                        <button className="au-link" type="button" onClick={() => setResetFor(u.id)}>
                          Reset password
                        </button>
                        {!self && (
                          <button
                            className="au-link"
                            type="button"
                            onClick={() =>
                              act(`${u.email} ${u.is_active ? 'deactivated' : 'activated'}.`, () =>
                                usersApi.update(u.id, { is_active: !u.is_active }),
                              )
                            }
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {users === null && !error && <p className="au-mute au-pad">Loading…</p>}
      </div>
    </PageFrame>
  )
}

function AddUser({ onDone, onError }: { onDone: (email: string) => void; onError: (m: string | null) => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('viewer')
  const [password, setPassword] = useState('')
  const [created, setCreated] = useState<{ email: string; password: string } | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    onError(null)
    try {
      const u = await usersApi.create({ email, full_name: name, password, role })
      setCreated({ email: u.email, password })
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Could not create the user.')
    }
  }

  if (created)
    return (
      <div className="au-panel">
        <p>
          <strong>{created.email}</strong> was created. Share this password with them over a private channel;
          it will not be shown again.
        </p>
        <code className="au-secret">{created.password}</code>
        <div className="au-row">
          <button className="au-btn au-btn--small" type="button" onClick={() => navigator.clipboard?.writeText(created.password)}>
            Copy
          </button>
          <button className="au-btn au-btn--small au-btn--ghost" type="button" onClick={() => onDone(created.email)}>
            Done
          </button>
        </div>
      </div>
    )

  return (
    <form className="au-panel au-form au-form--grid" onSubmit={submit} noValidate>
      <label className="au-field">
        <span>Full name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} required />
      </label>
      <label className="au-field">
        <span>Email</span>
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label className="au-field">
        <span>Role</span>
        <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
      </label>
      <label className="au-field">
        <span>Starting password</span>
        <div className="au-row">
          <input value={password} onChange={(e) => setPassword(e.target.value)} required minLength={12} />
          <button className="au-btn au-btn--small au-btn--ghost" type="button" onClick={() => setPassword(generatePassword())}>
            Generate
          </button>
        </div>
      </label>
      <div>
        <button className="au-btn au-btn--small" type="submit" disabled={!name || !email || password.length < 12}>
          Create user
        </button>
      </div>
    </form>
  )
}

function ResetPassword({ onSave, onCancel }: { onSave: (pw: string) => void; onCancel: () => void }) {
  const [pw, setPw] = useState('')
  return (
    <span className="au-inline">
      <input value={pw} onChange={(e) => setPw(e.target.value)} placeholder="New password" aria-label="New password" />
      <button className="au-link" type="button" onClick={() => setPw(generatePassword())}>
        Generate
      </button>
      <button className="au-link" type="button" disabled={pw.length < 12} onClick={() => onSave(pw)}>
        Save
      </button>
      <button className="au-link" type="button" onClick={onCancel}>
        Cancel
      </button>
    </span>
  )
}
