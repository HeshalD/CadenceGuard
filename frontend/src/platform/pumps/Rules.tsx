import { useMemo, useState, type FormEvent } from 'react'
import type { FeaturesMetaOut } from '../../dashboard/api/types'
import '../auth/auth.css'
import { rulesApi } from './api'
import { formatDuration, NAME_HINT, NAME_RE, ruleSummary } from './format'
import './pumps.css'
import {
  AGGREGATIONS,
  MEASUREMENTS,
  OPERATORS,
  SEVERITIES,
  type Aggregation,
  type Measurement,
  type Operator,
  type Pump,
  type Rule,
  type RuleInput,
  type RuleKind,
  type Severity,
} from './types'

const UNITS = [
  { label: 'seconds', factor: 1 },
  { label: 'minutes', factor: 60 },
  { label: 'hours', factor: 3600 },
]

/** A length of time typed as a number plus a unit; the value is always in seconds. */
function DurationInput({ value, onChange, label }: { value: number; onChange: (seconds: number) => void; label: string }) {
  const [factor, setFactor] = useState(() => (value >= 3600 && value % 3600 === 0 ? 3600 : value >= 60 && value % 60 === 0 ? 60 : 1))
  return (
    <div className="au-row">
      <input
        type="number"
        min={0}
        step="any"
        aria-label={label}
        value={Number.isFinite(value / factor) ? String(value / factor) : ''}
        onChange={(e) => onChange(Math.round(Number(e.target.value) * factor))}
      />
      <select aria-label={`${label} unit`} value={factor} onChange={(e) => setFactor(Number(e.target.value))}>
        {UNITS.map((u) => (
          <option key={u.factor} value={u.factor}>
            {u.label}
          </option>
        ))}
      </select>
    </div>
  )
}

interface FormProps {
  pumps: Pump[]
  meta: FeaturesMetaOut | undefined
  initial?: Rule
  presetPump?: string | null
  onSaved: (message: string) => void
  onCancel: () => void
  onError: (message: string | null) => void
}

function RuleForm({ pumps, meta, initial, presetPump = null, onSaved, onCancel, onError }: FormProps) {
  const [name, setName] = useState(initial?.name ?? '')
  const [scope, setScope] = useState<string>(initial ? (initial.pump_id ?? '') : (presetPump ?? ''))
  const [kind, setKind] = useState<RuleKind>(initial?.kind ?? 'threshold')
  const [measurement, setMeasurement] = useState<Measurement>(initial?.measurement ?? 'mech')
  const [field, setField] = useState(initial?.field ?? '')
  const [agg, setAgg] = useState<Aggregation>(initial?.agg ?? 'mean')
  const [windowS, setWindowS] = useState(initial?.window_s ?? 300)
  const [op, setOp] = useState<Operator>(initial?.op ?? 'gt')
  const [threshold, setThreshold] = useState(initial ? String(initial.threshold) : '')
  const [severity, setSeverity] = useState<Severity>(initial?.severity ?? 'warning')
  const [forS, setForS] = useState(initial?.for_s ?? 0)
  const [cooldownS, setCooldownS] = useState(initial?.cooldown_s ?? 900)
  const [enabled, setEnabled] = useState(initial?.is_enabled ?? true)
  const [busy, setBusy] = useState(false)

  // A1/A2 fields come from the dashboard's field list (true/false flags excluded: rules compare numbers).
  const groups = useMemo(() => {
    const out = new Map<string, { name: string; text: string }[]>()
    if (!meta || measurement === 'fused_features') return out
    for (const [fname, f] of Object.entries(meta.fields)) {
      if (f.measurement !== measurement || f.unit === 'bool') continue
      const family = meta.families[f.family]?.label ?? f.family
      const list = out.get(family) ?? []
      list.push({ name: fname, text: `${f.label} (${fname}${f.unit ? `, ${f.unit}` : ''})` })
      out.set(family, list)
    }
    return out
  }, [meta, measurement])

  const thresholdNumber = Number(threshold)
  const fieldOk = NAME_RE.test(field.trim())
  const valid = name.trim() !== '' && fieldOk && threshold.trim() !== '' && Number.isFinite(thresholdNumber)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    onError(null)
    const payload: RuleInput = {
      pump_id: scope || null,
      name: name.trim(),
      description: initial?.description ?? null,
      kind,
      measurement,
      field: field.trim(),
      agg,
      window_s: Math.max(10, windowS),
      op,
      threshold: thresholdNumber,
      severity,
      for_s: forS,
      cooldown_s: cooldownS,
      is_enabled: enabled,
    }
    try {
      if (initial) await rulesApi.update(initial.id, payload)
      else await rulesApi.create(payload)
      onSaved(initial ? `Saved “${payload.name}”.` : `Created “${payload.name}”.`)
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Could not save the rule.')
      setBusy(false)
    }
  }

  return (
    <form className="au-panel au-form au-form--grid pm-ruleform" onSubmit={submit} noValidate>
      <label className="au-field pm-span2">
        <span>Rule name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Bearing too hot" required />
      </label>
      <label className="au-field">
        <span>Applies to</span>
        <select value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="">Every pump</option>
          {pumps.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.pump_id})
            </option>
          ))}
        </select>
      </label>
      <label className="au-field">
        <span>Type</span>
        <select value={kind} onChange={(e) => setKind(e.target.value as RuleKind)}>
          <option value="threshold">Sensor threshold</option>
          <option value="ml_score">ML anomaly score</option>
        </select>
      </label>

      <label className="au-field">
        <span>Data from</span>
        <select
          value={measurement}
          onChange={(e) => {
            setMeasurement(e.target.value as Measurement)
            setField('')
          }}
        >
          {MEASUREMENTS.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>
      </label>
      <label className="au-field pm-span2">
        <span>{kind === 'ml_score' ? 'Score field' : 'Sensor value'}</span>
        {measurement === 'fused_features' ? (
          <input
            value={field}
            onChange={(e) => setField(e.target.value)}
            placeholder="field name from B, e.g. anomaly_score"
            aria-invalid={field.trim() !== '' && !fieldOk}
            required
          />
        ) : (
          <select value={field} onChange={(e) => setField(e.target.value)} required>
            <option value="">Choose…</option>
            {[...groups.entries()].map(([family, items]) => (
              <optgroup key={family} label={family}>
                {items.map((i) => (
                  <option key={i.name} value={i.name}>
                    {i.text}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        )}
        {measurement === 'fused_features' && field.trim() !== '' && !fieldOk && (
          <small className="pm-hint" role="note">
            {NAME_HINT}
          </small>
        )}
      </label>

      <label className="au-field">
        <span>Look at</span>
        <select value={agg} onChange={(e) => setAgg(e.target.value as Aggregation)}>
          {AGGREGATIONS.map((a) => (
            <option key={a.value} value={a.value}>
              {a.label}
            </option>
          ))}
        </select>
      </label>
      <div className="au-field">
        <span>Over the last</span>
        <DurationInput label="Window" value={windowS} onChange={setWindowS} />
      </div>

      <label className="au-field">
        <span>Raise an alert when it</span>
        <select value={op} onChange={(e) => setOp(e.target.value as Operator)}>
          {OPERATORS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.words}
            </option>
          ))}
        </select>
      </label>
      <label className="au-field">
        <span>Threshold</span>
        <input
          type="number"
          step="any"
          value={threshold}
          onChange={(e) => setThreshold(e.target.value)}
          placeholder="e.g. 80"
          required
        />
      </label>

      <label className="au-field">
        <span>Severity</span>
        <select value={severity} onChange={(e) => setSeverity(e.target.value as Severity)}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <div className="au-field">
        <span>Must last at least</span>
        <DurationInput label="Hold time" value={forS} onChange={setForS} />
      </div>
      <div className="au-field">
        <span>Repeat no more often than</span>
        <DurationInput label="Cooldown" value={cooldownS} onChange={setCooldownS} />
      </div>
      <label className="pm-check">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Rule is on
      </label>

      <div className="au-row pm-span2">
        <button className="au-btn au-btn--small" type="submit" disabled={!valid || busy}>
          {busy ? 'Saving…' : initial ? 'Save rule' : 'Create rule'}
        </button>
        <button className="au-btn au-btn--small au-btn--ghost" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}

export function RulesSection({
  pumps,
  rules,
  meta,
  reload,
  setNotice,
  setError,
}: {
  pumps: Pump[]
  rules: Rule[]
  meta: FeaturesMetaOut | undefined
  reload: () => void
  setNotice: (m: string | null) => void
  setError: (m: string | null) => void
}) {
  const [filter, setFilter] = useState<string>('all') // all | global | <pump uuid>
  const [form, setForm] = useState<{ rule?: Rule } | null>(null)

  const shown = rules.filter((r) => filter === 'all' || (filter === 'global' ? r.pump_id === null : r.pump_id === filter))
  const pumpName = (id: string | null) => (id === null ? 'Every pump' : (pumps.find((p) => p.id === id)?.name ?? 'Unknown pump'))

  async function act(message: string, run: () => Promise<unknown>) {
    setError(null)
    setNotice(null)
    try {
      await run()
      setNotice(message)
      reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work.')
    }
  }

  return (
    <section className="pm-section">
      <div className="au-toolbar">
        <h2 className="pm-h2">Alert rules</h2>
        <div className="au-row">
          <select aria-label="Show rules for" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All rules</option>
            <option value="global">Rules for every pump</option>
            {pumps.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <button className="au-btn au-btn--small" type="button" onClick={() => setForm(form ? null : {})}>
            {form ? 'Close' : 'Add rule'}
          </button>
        </div>
      </div>
      <p className="au-sub">
        A rule watches one sensor value and raises an alert when it crosses the threshold. Rules are saved now; the
        alert engine that evaluates them and sends notifications is the next step.
      </p>

      {form && (
        <RuleForm
          key={form.rule?.id ?? 'new'}
          pumps={pumps}
          meta={meta}
          initial={form.rule}
          presetPump={filter !== 'all' && filter !== 'global' ? filter : null}
          onCancel={() => setForm(null)}
          onError={setError}
          onSaved={(m) => {
            setForm(null)
            setNotice(m)
            reload()
          }}
        />
      )}

      <div className="au-tablewrap">
        <table className="au-table">
          <thead>
            <tr>
              <th>Rule</th>
              <th>Applies to</th>
              <th>Severity</th>
              <th>On</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.id} className={r.is_enabled ? '' : 'is-off'}>
                <td>
                  <strong>
                    {r.name} {r.kind === 'ml_score' && <span className="au-chip">ML</span>}
                  </strong>
                  <span className="au-mute">{ruleSummary(r, meta)}</span>
                  <span className="au-mute">Repeat at most every {formatDuration(r.cooldown_s)}</span>
                </td>
                <td>{pumpName(r.pump_id)}</td>
                <td>
                  <span className={`au-chip pm-sev pm-sev--${r.severity}`}>{r.severity}</span>
                </td>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`${r.name} is on`}
                    checked={r.is_enabled}
                    onChange={(e) =>
                      act(`${r.name} ${e.target.checked ? 'turned on' : 'turned off'}.`, () =>
                        rulesApi.update(r.id, { is_enabled: e.target.checked }),
                      )
                    }
                  />
                </td>
                <td className="au-actions">
                  <button className="au-link" type="button" onClick={() => setForm({ rule: r })}>
                    Edit
                  </button>
                  <button
                    className="au-link"
                    type="button"
                    onClick={() => {
                      if (window.confirm(`Delete the rule “${r.name}”?`)) void act(`Deleted “${r.name}”.`, () => rulesApi.remove(r.id))
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length === 0 && <p className="au-mute au-pad">No rules here yet.</p>}
      </div>
    </section>
  )
}
