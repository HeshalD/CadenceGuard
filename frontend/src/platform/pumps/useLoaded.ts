import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

export interface Loaded<T> {
  data: T | undefined
  error: string | undefined
  /** True only until the first answer; a reload keeps showing the previous data. */
  loading: boolean
  reload: () => void
}

/** Load once on mount, and again whenever `reload()` is called. State is set only after the request settles. */
export function useLoaded<T>(load: () => Promise<T>): Loaded<T> {
  const [version, setVersion] = useState(0)
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const loadRef = useRef(load)
  useLayoutEffect(() => {
    loadRef.current = load
  })

  useEffect(() => {
    let live = true
    loadRef.current().then(
      (data) => {
        if (live) setState({ data, loading: false })
      },
      (e: unknown) => {
        if (live) setState((prev) => ({ data: prev.data, error: e instanceof Error ? e.message : String(e), loading: false }))
      },
    )
    return () => {
      live = false
    }
  }, [version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  return { data: state.data, error: state.error, loading: state.loading, reload }
}
