import { useState, type FormEvent } from 'react'
import { api } from '../../dashboard/api/client'
import '../auth/auth.css'
import PageFrame from '../auth/PageFrame'
import { pumpsApi, rulesApi } from './api'
import { NAME_HINT, NAME_RE } from './format'
import { RulesSection } from './Rules'
import './pumps.css'
import type { DiscoveredPump, Pump } from './types'
import { useLoaded } from './useLoaded'

interface PumpFormProps {
  initial?: Pump
  preset?: DiscoveredPump
  onSaved: (message: string) => void
  onCancel: () => void
  onError: (message: string | null) => void
}

function PumpForm({ initial, preset, onSaved, onCancel, onError }: PumpFormProps) {
  const [pumpId, setPumpId] = useState(initial?.pump_id ?? preset?.pump_id ?? '')
  const [name, setName] = useState(initial?.name ?? '')
  const [site, setSite] = useState(initial?.site ?? preset?.site ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [busy, setBusy] = useState(false)
  const idOk = !!initial || NAME_RE.test(pumpId.trim())

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    onError(null)
    try {
      if (initial) {
        await pumpsApi.update(initial.id, { name, site: site || null, description: description || null })
        onSaved(`Saved ${name}.`)
      } else {
        await pumpsApi.create({ pump_id: pumpId.trim(), name, site: site || null, description: description || null })
        onSaved(`Registered ${name}.`)
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Could not save the pump.')
      setBusy(false)
    }
  }

  return (
    <form className="au-panel au-form au-form--grid" onSubmit={submit} noValidate>
      <label className="au-field">
        <span>Pump ID (as in InfluxDB)</span>
        <input
          value={pumpId}
          onChange={(e) => setPumpId(e.target.value)}
          disabled={!!initial}
          title={initial ? 'The pump ID links this record to its sensor data and cannot be changed' : undefined}
          placeholder="e.g. P1"
          aria-invalid={!idOk}
          required
        />
        {!idOk && pumpId.trim() !== '' && (
          <small className="pm-hint" role="note">
            {NAME_HINT}
          </small>
        )}
      </label>
      <label className="au-field">
        <span>Display name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Intake pump 1" required />
      </label>
      <label className="au-field">
        <span>Site</span>
        <input value={site} onChange={(e) => setSite(e.target.value)} placeholder="e.g. Badulla" />
      </label>
      <label className="au-field">
        <span>Notes</span>
        <input value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      <div className="au-row">
        <button className="au-btn au-btn--small" type="submit" disabled={busy || !name.trim() || !pumpId.trim() || !idOk}>
          {busy ? 'Saving…' : initial ? 'Save' : 'Register pump'}
        </button>
        <button className="au-btn au-btn--small au-btn--ghost" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}

export default function PumpsAdmin() {
  const pumps = useLoaded(() => pumpsApi.list())
  const rules = useLoaded(() => rulesApi.list())
  const discovered = useLoaded(() => pumpsApi.discovered())
  const meta = useLoaded(() => api.meta())
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [form, setForm] = useState<{ pump?: Pump; preset?: DiscoveredPump } | null>(null)

  const reloadAll = () => {
    pumps.reload()
    rules.reload()
    discovered.reload()
  }

  async function act(message: string, run: () => Promise<unknown>) {
    setError(null)
    setNotice(null)
    try {
      await run()
      setNotice(message)
      reloadAll()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work.')
    }
  }

  const list = pumps.data ?? []
  const waiting = discovered.data ?? []

  return (
    <PageFrame title="Pumps and alert rules">
      {(error || pumps.error) && (
        <div className="au-error" role="alert">
          {error ?? pumps.error}
        </div>
      )}
      {notice && (
        <div className="au-note" role="status">
          {notice}
        </div>
      )}

      {waiting.length > 0 && (
        <div className="au-panel pm-discovered">
          <strong>Sending data, not registered yet</strong>
          <div className="pm-chips">
            {waiting.map((d) => (
              <span key={d.pump_id} className="pm-chip">
                <code>{d.pump_id}</code>
                {d.site && <span className="au-mute">{d.site}</span>}
                {d.is_simulated && <span className="au-chip">simulated</span>}
                <button className="au-link" type="button" onClick={() => setForm({ preset: d })}>
                  Register
                </button>
              </span>
            ))}
          </div>
        </div>
      )}
      {discovered.error && (
        <p className="au-mute">Could not check InfluxDB for unregistered pumps: {discovered.error}</p>
      )}

      <section className="pm-section">
        <div className="au-toolbar">
          <h2 className="pm-h2">Pumps</h2>
          <button className="au-btn au-btn--small" type="button" onClick={() => setForm(form ? null : {})}>
            {form ? 'Close' : 'Register a pump'}
          </button>
        </div>
        <p className="au-sub">
          The pump ID must match the <code>pump_id</code> tag its sensors write to InfluxDB. Deactivate a retired pump
          instead of deleting it, so its rules and history stay understandable.
        </p>

        {form && (
          <PumpForm
            key={form.pump?.id ?? form.preset?.pump_id ?? 'new'}
            initial={form.pump}
            preset={form.preset}
            onCancel={() => setForm(null)}
            onError={setError}
            onSaved={(m) => {
              setForm(null)
              setNotice(m)
              reloadAll()
            }}
          />
        )}

        <div className="au-tablewrap">
          <table className="au-table">
            <thead>
              <tr>
                <th>Pump</th>
                <th>Status</th>
                <th>Its own rules</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.id} className={p.is_active ? '' : 'is-off'}>
                  <td>
                    <strong>{p.name}</strong>
                    <span className="au-mute">
                      <code>{p.pump_id}</code>
                      {p.site ? ` · ${p.site}` : ''}
                    </span>
                    {p.description && <span className="au-mute">{p.description}</span>}
                  </td>
                  <td>
                    <span className={`au-chip ${p.is_active ? 'au-chip--on' : 'au-chip--off'}`}>
                      {p.is_active ? 'active' : 'deactivated'}
                    </span>
                  </td>
                  <td>{p.rule_count}</td>
                  <td className="au-actions">
                    <button className="au-link" type="button" onClick={() => setForm({ pump: p })}>
                      Edit
                    </button>
                    <button
                      className="au-link"
                      type="button"
                      onClick={() =>
                        act(`${p.name} ${p.is_active ? 'deactivated' : 'activated'}.`, () =>
                          pumpsApi.update(p.id, { is_active: !p.is_active }),
                        )
                      }
                    >
                      {p.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                    <button
                      className="au-link"
                      type="button"
                      onClick={() => {
                        const extra = p.rule_count ? ` Its ${p.rule_count} rule${p.rule_count === 1 ? '' : 's'} will be deleted too.` : ''
                        if (window.confirm(`Delete ${p.name}?${extra}`)) void act(`Deleted ${p.name}.`, () => pumpsApi.remove(p.id))
                      }}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!pumps.loading && list.length === 0 && <p className="au-mute au-pad">No pumps registered yet.</p>}
        </div>
      </section>

      <RulesSection
        pumps={list}
        rules={rules.data ?? []}
        meta={meta.data}
        reload={reloadAll}
        setNotice={setNotice}
        setError={setError}
      />
    </PageFrame>
  )
}
