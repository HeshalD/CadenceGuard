import { useEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Bell from '../alerts/Bell'
import { useAuth } from './context'
import { portalPath } from './portals'
import './auth.css'

/** Who is signed in, with links to change the password, manage users (admins) and sign out. */
export default function AccountMenu() {
  const { user, hasRole, signOut } = useAuth()
  const navigate = useNavigate()
  const ref = useRef<HTMLDetailsElement>(null)

  // Close when clicking anywhere else.
  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [])

  if (!user) return null
  const close = () => {
    if (ref.current) ref.current.open = false
  }

  return (
    <>
    <Bell />
    <details className="au-menu" ref={ref}>
      <summary className="au-menu__btn" title={user.email}>
        {user.full_name}
      </summary>
      <div className="au-menu__panel">
        <div className="au-menu__who">
          <strong>{user.full_name}</strong>
          <span>{user.email}</span>
          <span className="au-chip">{user.role}</span>
        </div>
        <Link to="/alerts" onClick={close}>
          Alerts
        </Link>
        <Link to="/account/password" onClick={close}>
          Change password
        </Link>
        {hasRole('admin') && (
          <>
            <Link to="/admin/users" onClick={close}>
              Manage users
            </Link>
            <Link to="/admin/pumps" onClick={close}>
              Pumps and alert rules
            </Link>
          </>
        )}
        <button
          type="button"
          onClick={async () => {
            close()
            const back = portalPath(user.role) // the page this person signs in through
            await signOut()
            navigate(back, { replace: true })
          }}
        >
          Sign out
        </button>
      </div>
    </details>
    </>
  )
}
