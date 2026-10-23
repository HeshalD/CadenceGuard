import { useState, type ReactNode } from 'react'
import type { NodeState } from '../api/types'
import { formatAge, formatTime } from '../lib/data'
import Logo from '../../components/Logo'

export type BadgeKind = 'uncal' | 'na' | 'derived' | 'info'

const BADGE_TEXT: Record<BadgeKind, string> = {
  uncal: 'Uncalibrated',
  na: 'N/A',
  derived: 'Derived',
  info: '',
}

export function Badge({ kind, children, title }: { kind: BadgeKind; children?: ReactNode; title?: string }) {
  return (
    <span className={`db-badge db-badge--${kind}`} title={title}>
      {children ?? BADGE_TEXT[kind]}
    </span>
  )
}

const STATE_ICON: Record<NodeState, string> = { online: '●', stale: '◐', offline: '○' }

export function StateChip({
  label,
  state,
  lastSeen,
  ageS,
  detail,
}: {
  label: string
  state: NodeState
  lastSeen?: string | null
  ageS?: number | null
  detail?: string
}) {
  return (
    <div className={`db-chip db-chip--${state}`}>
      <span className="db-chip__icon" aria-hidden="true">
        {STATE_ICON[state]}
      </span>
      <span className="db-chip__label">{label}</span>
      <span className="db-chip__state">{state}</span>
      <span className="db-chip__meta" title={lastSeen ? new Date(lastSeen).toISOString() : undefined}>
        {lastSeen ? `last seen ${formatTime(lastSeen)} · ${formatAge(ageS)}` : 'no messages found'}
        {detail ? ` · ${detail}` : ''}
      </span>
    </div>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="db-state" role="status">
      <Logo size={34} loading stroke={9} />
      <span>{label}…</span>
    </div>
  )
}

export function ErrorBox({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="db-state db-state--error" role="alert">
      <strong>Couldn’t load this data.</strong>
      <span>{error.message}</span>
      {onRetry && (
        <button type="button" className="db-btn db-btn--small" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}

export function Empty({ children = 'No data in this range' }: { children?: ReactNode }) {
  return <div className="db-state db-state--empty">{children}</div>
}

export interface PanelProps {
  title: ReactNode
  subtitle?: ReactNode
  badges?: ReactNode
  loading?: boolean
  refreshing?: boolean
  error?: Error
  onRetry?: () => void
  empty?: boolean
  emptyText?: ReactNode
  onCsv?: () => void
  table?: () => ReactNode
  children?: ReactNode
  className?: string
}

/** A chart card with uniform loading / error / empty states and a CSV + table escape hatch. */
export function Panel({
  title,
  subtitle,
  badges,
  loading,
  refreshing,
  error,
  onRetry,
  empty,
  emptyText,
  onCsv,
  table,
  children,
  className = '',
}: PanelProps) {
  const [showTable, setShowTable] = useState(false)
  const ready = !loading && !error && !empty
  return (
    <section className={`db-panel ${className}`} aria-busy={loading || refreshing}>
      <header className="db-panel__head">
        <div>
          <h3 className="db-panel__title">{title}</h3>
          {subtitle && <p className="db-panel__sub">{subtitle}</p>}
        </div>
        <div className="db-panel__tools">
          {badges}
          {refreshing && <span className="db-refreshing" title="Refreshing" aria-label="Refreshing" />}
          {ready && table && (
            <button type="button" className="db-btn db-btn--small" aria-pressed={showTable} onClick={() => setShowTable((v) => !v)}>
              {showTable ? 'Chart' : 'Table'}
            </button>
          )}
          {ready && onCsv && (
            <button type="button" className="db-btn db-btn--small" onClick={onCsv}>
              CSV
            </button>
          )}
        </div>
      </header>
      <div className="db-panel__body">
        {loading ? (
          <Spinner />
        ) : error ? (
          <ErrorBox error={error} onRetry={onRetry} />
        ) : empty ? (
          <Empty>{emptyText}</Empty>
        ) : showTable && table ? (
          <div className="db-table-wrap">{table()}</div>
        ) : (
          children
        )}
      </div>
    </section>
  )
}
