import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Logo from '../../components/Logo'
import AccountMenu from './AccountMenu'
import { useAuth } from './context'
import './auth.css'

/** Header and width for the account and admin pages that live outside the monitoring dashboard. */
export default function PageFrame({ title, children }: { title: string; children: ReactNode }) {
  const { hasRole } = useAuth()
  return (
    <div className="au-page">
      <header className="au-top">
        <Link to="/dashboard" className="au-brand au-brand--link">
          <Logo size={28} stroke={11} />
          <span>CadenceGuard</span>
        </Link>
        <nav className="au-top__right">
          <Link to="/dashboard">Dashboard</Link>
          <Link to="/alerts">Alerts</Link>
          {hasRole('admin') && <Link to="/admin/users">Users</Link>}
          {hasRole('admin') && <Link to="/admin/pumps">Pumps and rules</Link>}
          <AccountMenu />
        </nav>
      </header>
      <main className="au-main">
        <h1 className="au-h1">{title}</h1>
        {children}
      </main>
    </div>
  )
}
