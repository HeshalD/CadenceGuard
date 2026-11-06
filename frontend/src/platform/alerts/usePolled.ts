import { useCallback, useEffect, useLayoutEffect, useRef, useState, type DependencyList } from 'react'

export interface Polled<T> {
  data: T | undefined
  error: string | undefined
  loading: boolean
  reload: () => void
}

/**
 * Load now, whenever `deps` change, and every `everyMs` while the tab is visible. A failed refresh keeps
 * showing the last good data (with the error), so a brief network blip does not blank the page.
 */
export function usePolled<T>(load: () => Promise<T>, deps: DependencyList, everyMs = 30_000): Polled<T> {
  const [tick, setTick] = useState(0)
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const loadRef = useRef(load)
  useLayoutEffect(() => {
    loadRef.current = load
  })

  useEffect(() => {
    let live = true
    const run = () =>
      loadRef.current().then(
        (data) => {
          if (live) setState({ data, loading: false })
        },
        (e: unknown) => {
          if (live) setState((p) => ({ data: p.data, error: e instanceof Error ? e.message : String(e), loading: false }))
        },
      )
    void run()
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void run()
    }, everyMs)
    return () => {
      live = false
      window.clearInterval(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, everyMs, ...deps])

  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, loading: state.loading, data: state.data, error: state.error, reload }
}

/** "5 min ago", "2 h ago", "3 d ago". */
export function ago(iso: string | null, now = Date.now()): string {
  if (!iso) return ''
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86_400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86_400)} d ago`
}

export function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : ''
}
