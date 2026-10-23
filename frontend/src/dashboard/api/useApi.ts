import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

export interface ApiState<T> {
  data: T | undefined
  error: Error | undefined
  loading: boolean // first load for this key
  refreshing: boolean // background refresh with data already shown
  reload: () => void
}

interface Result<T> {
  key: string | null
  req: string | null
  data?: T
  error?: Error
}

/**
 * Fetch `key` with `fetcher`, re-fetching whenever `key` or `tick` changes.
 * A null key disables the request. Data stays on screen during a refresh of
 * the same key; a different key never shows the previous key's data.
 */
export function useApi<T>(
  key: string | null,
  fetcher: (signal: AbortSignal) => Promise<T>,
  tick = 0,
): ApiState<T> {
  const [manual, setManual] = useState(0)
  const [result, setResult] = useState<Result<T>>({ key: null, req: null })
  const fetcherRef = useRef(fetcher)
  useLayoutEffect(() => {
    fetcherRef.current = fetcher
  })

  const req = key === null ? null : `${key}|${tick}|${manual}`

  useEffect(() => {
    if (key === null || req === null) return
    const ctrl = new AbortController()
    fetcherRef.current(ctrl.signal).then(
      (data) => setResult({ key, req, data }),
      (e: Error) => {
        if (e.name === 'AbortError') return
        setResult((prev) => ({ key, req, data: prev.key === key ? prev.data : undefined, error: e }))
      },
    )
    return () => ctrl.abort()
  }, [key, req])

  const reload = useCallback(() => setManual((n) => n + 1), [])
  const sameKey = result.key === key
  const data = sameKey ? result.data : undefined
  const pending = key !== null && result.req !== req
  return {
    data,
    error: sameKey ? result.error : undefined,
    loading: pending && data === undefined,
    refreshing: pending && data !== undefined,
    reload,
  }
}
