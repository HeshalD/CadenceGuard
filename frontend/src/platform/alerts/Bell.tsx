import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/context'
import { notificationsApi } from './api'
import type { NotificationItem } from './types'
import { ago } from './usePolled'
import './alerts.css'

/** The notification bell: unread count, the latest notifications, and a way into the full alert list. */
export default function Bell() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [unread, setUnread] = useState(0)
  const [items, setItems] = useState<NotificationItem[] | null>(null)
  const [error, setError] = useState(false)
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  const refreshCount = useCallback(() => {
    notificationsApi.unread().then(
      (r) => setUnread(r.unread),
      () => undefined, // a missed poll is not worth interrupting anyone for
    )
  }, [])

  useEffect(() => {
    if (!user) return
    refreshCount()
    const t = window.setInterval(() => {
      if (document.visibilityState === 'visible') refreshCount()
    }, 30_000)
    return () => window.clearInterval(t)
  }, [user, refreshCount])

  useEffect(() => {
    if (!open) return
    let live = true
    notificationsApi.list().then(
      (r) => {
        if (live) {
          setItems(r)
          setError(false)
        }
      },
      () => live && setError(true),
    )
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      live = false
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!user) return null

  async function openItem(n: NotificationItem) {
    setOpen(false)
    if (!n.read_at) notificationsApi.markRead([n.id]).then((r) => setUnread(r.unread), () => undefined)
    navigate(`/alerts?alert=${n.alert.id}`)
  }

  return (
    <div className="al-bell" ref={ref}>
      <button
        type="button"
        className="al-bell__btn"
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7" />
          <path d="M10 20a2 2 0 0 0 4 0" />
        </svg>
        {unread > 0 && <span className="al-bell__count">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="al-bell__panel" role="dialog" aria-label="Notifications">
          <div className="al-bell__head">
            <strong>Notifications</strong>
            {unread > 0 && (
              <button
                type="button"
                className="au-link"
                onClick={() => {
                  notificationsApi.markAllRead().then(
                    (r) => {
                      setUnread(r.unread)
                      setItems((cur) => cur && cur.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() })))
                    },
                    () => undefined,
                  )
                }}
              >
                Mark all read
              </button>
            )}
          </div>
          {error && <p className="al-bell__empty">Could not load notifications.</p>}
          {!error && items === null && <p className="al-bell__empty">Loading…</p>}
          {!error && items?.length === 0 && <p className="al-bell__empty">Nothing yet. You will see alerts here.</p>}
          <ul className="al-bell__list">
            {items?.map((n) => (
              <li key={n.id}>
                <button type="button" className={`al-bell__item${n.read_at ? '' : ' is-unread'}`} onClick={() => openItem(n)}>
                  <span className={`al-dot al-dot--${n.event === 'resolved' ? 'ok' : n.alert.severity}`} aria-hidden="true" />
                  <span className="al-bell__text">
                    <span className="al-bell__title">
                      {n.event === 'resolved' ? 'Resolved: ' : ''}
                      {n.alert.title}
                    </span>
                    <span className="al-bell__meta">{ago(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <Link className="al-bell__all" to="/alerts" onClick={() => setOpen(false)}>
            View all alerts
          </Link>
        </div>
      )}
    </div>
  )
}
