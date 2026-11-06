import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import Logo from '../../components/Logo'
import { useAuth } from './context'
import { lastPortalPath } from './portals'
import type { Role } from './types'

/**
 * Renders its children only for a signed-in user (optionally with at least `role`).
 * Anonymous visitors go to `loginPath`, or to the sign-in page they used last.
 */
export function RequireAuth({
  children,
  role,
  loginPath,
}: {
  children: ReactNode
  role?: Role
  loginPath?: string
}) {
  const { status, hasRole } = useAuth()
  const location = useLocation()

  if (status === 'loading')
    return (
      <div className="app-loading" role="status" aria-label="Loading">
        <Logo size={64} loading />
      </div>
    )

  if (status === 'anonymous')
    return <Navigate to={loginPath ?? lastPortalPath()} replace state={{ from: `${location.pathname}${location.search}` }} />

  if (role && !hasRole(role))
    return (
      <div className="au-center">
        <div className="au-card">
          <h1 className="au-title">Not allowed</h1>
          <p className="au-sub">Your account does not have access to this page.</p>
          <Link className="au-btn au-btn--ghost" to="/dashboard">
            Back to the dashboard
          </Link>
        </div>
      </div>
    )

  return <>{children}</>
}
