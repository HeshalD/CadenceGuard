import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../dashboard/api/client'
import '../auth/auth.css'
import { useAuth } from '../auth/context'
import PageFrame from '../auth/PageFrame'
import { pumpsApi, rulesApi } from '../pumps/api'
import { ruleSummary } from '../pumps/format'
import { SEVERITIES } from '../pumps/types'
import { useLoaded } from '../pumps/useLoaded'
import { alertsApi } from './api'
import './alerts.css'
import SensorHealthPanel from './SensorHealthPanel'
import type { AlertItem, Severity, StatusFilter } from './types'
import { ago, usePolled, when } from './usePolled'

function AlertCard({ a, canAct, highlight, onChanged, onError }: {
  a: AlertItem
  canAct: boolean
  highlight: boolean
  onChanged: () => void
  onError: (m: string | null) => void
}) {
  const [busy, setBusy] = useState(false)
  async function act(run: () => Promise<unknown>) {
    setBusy(true)
    onError(null)
    try {
      await run()
      onChanged()
    } catch (e) {
      onError(e instanceof Error ? e.message : 'That did not work.')
    } finally {
      setBusy(false)
    }
  }
  const state =
    a.status === 'resolved'
      ? `Resolved ${a.resolved_reason === 'auto' ? 'automatically' : `by ${a.resolved_by ?? 'someone'}`} ${ago(a.resolved_at)}`
      : a.status === 'acknowledged'
        ? `Acknowledged by ${a.acknowledged_by ?? 'someone'} ${ago(a.acknowledged_at)}`
        : 'Not acknowledged'
  return (
    <article id={`alert-${a.id}`} className={`al-card al-card--${a.severity}${highlight ? ' is-target' : ''}${a.status === 'resolved' ? ' is-done' : ''}`}>
      <div className="al-card__top">
        <span className={`al-sev al-sev--${a.severity}`}>{a.severity}</span>
        <strong className="al-card__title">{a.title}</strong>
      </div>
      <p className="al-card__msg">{a.message}</p>
      <div className="al-card__meta">
        <span>Opened {when(a.opened_at)}</span>
        {a.status !== 'resolved' && <span>Last seen {ago(a.last_seen_at)}</span>}
        {a.occurrences > 1 && a.status !== 'resolved' && <span>Checked {a.occurrences} times</span>}
        <span>{state}</span>
      </div>
      {canAct && a.status !== 'resolved' && (
        <div className="al-card__actions">
          {a.status === 'open' && (
            <button type="button" className="au-btn au-btn--small" disabled={busy} onClick={() => act(() => alertsApi.acknowledge(a.id))}>
              Acknowledge
            </button>
          )}
          <button
            type="button"
            className="au-btn au-btn--small au-btn--ghost"
            disabled={busy}
            title="Closes the alert. If the problem is still there, a new alert is raised on the next check."
            onClick={() => act(() => alertsApi.resolve(a.id))}
          >
            Resolve
          </button>
        </div>
      )}
    </article>
  )
}

export default function Alerts() {
  const { hasRole } = useAuth()
  const [params] = useSearchParams()
  const target = params.get('alert') ?? ''
  const [status, setStatus] = useState<StatusFilter>(target ? 'all' : 'active')
  const [severity, setSeverity] = useState<Severity | ''>('')
  const [error, setError] = useState<string | null>(null)

  const alerts = usePolled(() => alertsApi.list(status, severity), [status, severity])
  const summary = usePolled(() => alertsApi.summary(), [])
  const pumps = useLoaded(() => pumpsApi.list())
  const rules = useLoaded(() => rulesApi.list())
  const meta = useLoaded(() => api.meta())

  const refresh = () => {
    alerts.reload()
    summary.reload()
  }

  // Scroll to the alert a notification pointed at.
  const found = alerts.data?.some((a) => a.id === target)
  useEffect(() => {
    if (target && found) document.getElementById(`alert-${target}`)?.scrollIntoView({ block: 'center' })
  }, [target, found])

  const s = summary.data
  const list = alerts.data ?? []
  const pumpName = (id: string | null) => pumps.data?.find((p) => p.id === id)?.name ?? 'Every pump'

  return (
    <PageFrame title="Alerts">
      {(error || alerts.error) && (
        <div className="au-error" role="alert">
          {error ?? alerts.error}
        </div>
      )}

      <div className="al-summary" aria-label="Active alerts">
        <span className="al-count al-count--critical" data-count="critical">
          <b>{s?.critical ?? '–'}</b> critical
        </span>
        <span className="al-count al-count--warning" data-count="warning">
          <b>{s?.warning ?? '–'}</b> warning
        </span>
        <span className="al-count al-count--info" data-count="info">
          <b>{s?.info ?? '–'}</b> info
        </span>
        {s && s.unacknowledged > 0 && <span className="au-mute">{s.unacknowledged} not acknowledged yet</span>}
      </div>

      <section className="pm-section">
        <h2 className="pm-h2">Sensor health</h2>
        <SensorHealthPanel pumps={pumps.data ?? []} />
      </section>

      <section className="pm-section">
        <div className="au-toolbar">
          <h2 className="pm-h2">Alerts</h2>
          <div className="au-row">
            <label className="al-select">
              Show
              <select value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)}>
                <option value="active">Active</option>
                <option value="resolved">Resolved</option>
                <option value="all">All</option>
              </select>
            </label>
            <label className="al-select">
              Severity
              <select value={severity} onChange={(e) => setSeverity(e.target.value as Severity | '')}>
                <option value="">Any</option>
                {SEVERITIES.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <div className="al-list">
          {list.map((a) => (
            <AlertCard
              key={a.id}
              a={a}
              canAct={hasRole('operator')}
              highlight={a.id === target}
              onChanged={refresh}
              onError={setError}
            />
          ))}
          {!alerts.loading && list.length === 0 && (
            <p className="au-mute au-pad">{status === 'active' ? 'No active alerts. Everything looks fine.' : 'Nothing to show.'}</p>
          )}
        </div>
      </section>

      <section className="pm-section">
        <h2 className="pm-h2">Alert rules in force</h2>
        <p className="au-sub">
          Besides the sensor checks above, these rules raise alerts.
          {hasRole('admin') ? ' Change them under Pumps and rules.' : ' An administrator manages them.'}
        </p>
        <div className="au-tablewrap">
          <table className="au-table">
            <tbody>
              {(rules.data ?? []).map((r) => (
                <tr key={r.id} className={r.is_enabled ? '' : 'is-off'}>
                  <td>
                    <strong>{r.name}</strong>
                    <span className="au-mute">{ruleSummary(r, meta.data)}</span>
                  </td>
                  <td className="au-mute">{pumpName(r.pump_id)}</td>
                  <td>
                    <span className={`al-sev al-sev--${r.severity}`}>{r.severity}</span>
                  </td>
                  <td className="au-mute">{r.is_enabled ? '' : 'off'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rules.loading && (rules.data ?? []).length === 0 && <p className="au-mute au-pad">No rules yet.</p>}
        </div>
      </section>
    </PageFrame>
  )
}
