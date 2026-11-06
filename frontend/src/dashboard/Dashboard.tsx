import { useEffect, useRef } from 'react'
import { NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import Logo from '../components/Logo'
import AccountMenu from '../platform/auth/AccountMenu'
import { DashboardProvider } from './DashboardContext'
import { useDashboard } from './context'
import { ErrorBox, Spinner } from './components/ui'
import { RANGES } from './lib/data'
import type { DashboardModule } from './module'
import { MODULES } from './registry'
import './dashboard.css'

export default function Dashboard() {
  return (
    <DashboardProvider>
      <Shell />
    </DashboardProvider>
  )
}

// Links from the earlier single-page layout.
const LEGACY: Record<string, string> = {
  mechanical: 'a1-mechanical/charts',
  water: 'a2-water-quality/charts',
  health: 'b-fusion',
  quality: 'a1-mechanical/quality',
}

// Redirects only if the browser is still on a dashboard address. This screen can finish loading (and mount its
// redirect) just after someone clicked a link to another page: React Router keeps the old screen up while the
// new page's code loads, and a redirect from the old screen would pull the person back. The real URL, already
// changed by the click, is the truth.
function Redirect({ to }: { to: string }) {
  const { search } = useLocation()
  const navigate = useNavigate()
  const done = useRef(false)
  useEffect(() => {
    if (done.current || !window.location.pathname.startsWith('/dashboard')) return
    done.current = true
    navigate({ pathname: `/dashboard/${to}`, search }, { replace: true })
  }, [navigate, to, search])
  return null
}

function useAvailableModules(): DashboardModule[] {
  const ctx = useDashboard()
  return MODULES.filter((m) => m.isAvailable?.(ctx) ?? true)
}

function Shell() {
  const { pumpId, pumps, health } = useDashboard()
  const available = useAvailableModules()

  let body
  if (pumps.loading) body = <Spinner label="Finding pumps" />
  else if (pumps.error && !pumps.data) body = <ErrorBox error={pumps.error} onRetry={pumps.reload} />
  else if (!pumpId)
    body = (
      <div className="db-notice">
        No pumps found in InfluxDB (bucket <code>pumps</code>, last 30 days). Nothing is shown until a node
        reports data.
      </div>
    )
  else
    body = (
      <Routes>
        <Route index element={<Redirect to={available[0]?.id ?? MODULES[0].id} />} />
        {Object.entries(LEGACY).map(([from, to]) => (
          <Route key={from} path={from} element={<Redirect to={to} />} />
        ))}
        {MODULES.map((m) => (
          <Route key={m.id} path={`${m.id}/*`} element={<ModuleView mod={m} />} />
        ))}
        <Route path="*" element={<Redirect to="" />} />
      </Routes>
    )

  return (
    <div className="db">
      <TopBar />
      {health.data && !health.data.influx_reachable && (
        <div className="db-alert" role="alert">
          InfluxDB is unreachable from the API. {health.data.detail}
        </div>
      )}
      {health.data?.influx_reachable && health.data.detail && (
        <div className="db-alert" role="alert">
          {health.data.detail}
        </div>
      )}
      <ComponentNav modules={available} />
      <main className="db-main">{body}</main>
    </div>
  )
}

/** One component's pages: a heading, its own page tabs, and the routed page. */
function ModuleView({ mod }: { mod: DashboardModule }) {
  const ctx = useDashboard()
  const { search } = useLocation()
  if (!(mod.isAvailable?.(ctx) ?? true)) {
    return ctx.health.loading ? <Spinner /> : <Redirect to="" />
  }
  return (
    <div className="db-module">
      <header className="db-module__head">
        <span className="db-module__code" aria-hidden="true">
          {mod.code}
        </span>
        <div>
          <h1 className="db-module__title">{mod.title}</h1>
          <p className="db-module__summary">{mod.summary}</p>
        </div>
      </header>
      <nav className="db-subtabs" aria-label={`${mod.label} pages`}>
        {mod.pages.map((p) => (
          <NavLink
            key={p.path}
            to={{ pathname: `/dashboard/${mod.id}${p.path ? `/${p.path}` : ''}`, search }}
            end
          >
            {p.label}
          </NavLink>
        ))}
      </nav>
      <Routes>
        {mod.pages.map((p) =>
          p.path === '' ? (
            <Route key="index" index element={p.element} />
          ) : (
            <Route key={p.path} path={p.path} element={p.element} />
          ),
        )}
        <Route path="*" element={<Redirect to={mod.id} />} />
      </Routes>
    </div>
  )
}

function TopBar() {
  const { pumps, pumpId, setPumpId, range, setRangeKey, autoRefresh, setAutoRefresh, refreshNow } = useDashboard()
  const list = pumps.data?.pumps ?? []
  const ids = list.map((p) => p.pump_id)
  if (pumpId && !ids.includes(pumpId)) ids.unshift(pumpId)

  return (
    <header className="db-top">
      <a href="/" className="db-brand" title="CadenceGuard home">
        <Logo size={28} stroke={11} />
        <span>
          CadenceGuard <em>Monitoring</em>
        </span>
      </a>

      <div className="db-controls">
        <label className="db-field">
          <span>Pump</span>
          <select value={pumpId ?? ''} onChange={(e) => setPumpId(e.target.value)} disabled={!ids.length}>
            {ids.map((id) => {
              const p = list.find((x) => x.pump_id === id)
              return (
                <option key={id} value={id}>
                  {id}
                  {p?.site ? ` · ${p.site}` : ''}
                </option>
              )
            })}
          </select>
        </label>

        <div className="db-seg" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button
              key={r.key}
              type="button"
              aria-pressed={r.key === range.key}
              onClick={() => setRangeKey(r.key)}
            >
              {r.label}
            </button>
          ))}
        </div>

        <label className="db-switch">
          <input type="checkbox" checked={autoRefresh} onChange={(e) => setAutoRefresh(e.target.checked)} />
          Auto-refresh 30 s
        </label>
        <button type="button" className="db-btn db-btn--small" onClick={refreshNow}>
          Refresh
        </button>

        <Connection />
        <AccountMenu />
      </div>
    </header>
  )
}

function Connection() {
  const { health, status } = useDashboard()
  let tone: 'good' | 'warn' | 'bad' = 'bad'
  let label = 'Checking…'
  let icon = '○'
  if (health.error) label = 'API unreachable'
  else if (health.data && !health.data.influx_reachable) label = 'InfluxDB unreachable'
  else if (status.error) label = 'Status unavailable'
  else if (status.data) {
    const o = status.data.overall
    tone = o === 'online' ? 'good' : o === 'degraded' ? 'warn' : 'bad'
    label = o === 'online' ? 'Both nodes live' : o === 'degraded' ? 'Degraded' : 'Nodes offline'
    icon = o === 'online' ? '●' : o === 'degraded' ? '◐' : '○'
  } else if (!health.data && !health.error) {
    tone = 'warn'
  }
  const nodes = status.data ? Object.values(status.data.nodes).map((n) => `${n.node.toUpperCase()}: ${n.state}`).join(' · ') : ''
  return (
    <span className={`db-conn db-conn--${tone}`} title={nodes || label} role="status">
      <span aria-hidden="true">{icon}</span> {label}
    </span>
  )
}

function ComponentNav({ modules }: { modules: DashboardModule[] }) {
  const { search } = useLocation()
  return (
    <nav className="db-tabs" aria-label="Components">
      {modules.map((m) => (
        <NavLink key={m.id} to={{ pathname: `/dashboard/${m.id}`, search }}>
          <span className="db-tabs__code">{m.code}</span>
          {m.label}
        </NavLink>
      ))}
    </nav>
  )
}
