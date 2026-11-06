import { useState } from 'react'
import type { Pump } from '../pumps/types'
import { alertsApi } from './api'
import type { SensorStatus } from './types'
import { ago, usePolled } from './usePolled'

const STATUS_WORDS: Record<SensorStatus, string> = {
  ok: 'Working',
  info: 'Notice',
  warning: 'Warning',
  critical: 'Problem',
}

/** One tile per sensor of the chosen pump. Colour comes from the sensor's worst active alert. */
export default function SensorHealthPanel({ pumps }: { pumps: Pump[] }) {
  const active = pumps.filter((p) => p.is_active)
  const [chosen, setChosen] = useState('')
  // Until someone picks a pump, show the first one.
  const pumpId = active.some((p) => p.id === chosen) ? chosen : (active[0]?.id ?? '')

  const health = usePolled(() => (pumpId ? alertsApi.sensors(pumpId) : Promise.resolve(undefined)), [pumpId])
  const h = health.data

  if (active.length === 0)
    return <p className="au-mute">No active pumps yet. Register a pump to see its sensors here.</p>

  return (
    <div className="al-health">
      <div className="au-toolbar">
        <label className="al-select">
          Pump
          <select value={pumpId} onChange={(e) => setChosen(e.target.value)}>
            {active.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.pump_id})
              </option>
            ))}
          </select>
        </label>
        {health.error && <span className="al-stale">Could not refresh: {health.error}</span>}
      </div>

      {h && !h.engine.alive && (
        <div className="au-error" role="alert">
          The alert engine is not reporting
          {h.engine.last_beat_at ? ` (last seen ${ago(h.engine.last_beat_at)})` : ' (it has not started yet)'}. Sensors
          below may look fine only because nothing is checking them. Tell an administrator.
        </div>
      )}

      <div className="al-tiles">
        {h?.sensors.map((s) => {
          const first = s.alerts[0]
          return (
            <div key={s.key} className={`al-tile al-tile--${s.status}`} data-sensor={s.key} data-status={s.status}>
              <div className="al-tile__top">
                <span className={`al-dot al-dot--${s.status}`} aria-hidden="true" />
                <strong>{s.label}</strong>
                <span className="au-mute al-tile__node">{s.node.toUpperCase()}</span>
              </div>
              <div className="al-tile__status">{STATUS_WORDS[s.status]}</div>
              {first ? (
                <p className="al-tile__why" title={first.message}>
                  {first.message}
                </p>
              ) : (
                <p className="al-tile__why au-mute">Sending data and reading normally.</p>
              )}
              {s.alerts.length > 1 && <span className="au-mute">+{s.alerts.length - 1} more</span>}
            </div>
          )
        })}
        {health.loading && !h && <p className="au-mute">Loading sensors…</p>}
      </div>
    </div>
  )
}
