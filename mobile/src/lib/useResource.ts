import { useFocusEffect } from 'expo-router'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { POLL_MS } from './config'
import type { Fetched } from './http'

export interface Resource<T> {
  data: T | undefined
  error: string | undefined
  /** The server could not be reached: `data` is the last copy saved on the phone. */
  stale: boolean
  fetchedAt: number | undefined
  loading: boolean
  refreshing: boolean
  refresh: () => void
}

/**
 * Load a resource, show the saved copy first, keep it fresh while the screen is visible and the app is in the
 * foreground, and support pull-to-refresh. `key` re-loads when it changes (a different pump, a filter...).
 */
export function useResource<T>(load: () => Promise<Fetched<T>>, key: string, pollMs: number | null = POLL_MS): Resource<T> {
  const [state, setState] = useState<{ data?: T; error?: string; stale: boolean; at?: number; loading: boolean }>({
    stale: false,
    loading: true,
  })
  const [refreshing, setRefreshing] = useState(false)
  const loadRef = useRef(load)
  useEffect(() => {
    loadRef.current = load
  })
  const seq = useRef(0)

  const run = useCallback(async (manual: boolean) => {
    const mine = ++seq.current
    if (manual) setRefreshing(true)
    try {
      const r = await loadRef.current()
      if (mine === seq.current) setState({ data: r.data, error: undefined, stale: r.stale, at: r.fetchedAt, loading: false })
    } catch (e) {
      if (mine === seq.current)
        setState((p) => ({ ...p, error: e instanceof Error ? e.message : String(e), loading: false }))
    } finally {
      if (manual && mine === seq.current) setRefreshing(false)
    }
  }, [])

  // New key: forget the old data and load.
  useEffect(() => {
    setState({ stale: false, loading: true })
    void run(false)
  }, [key, run])

  // Poll while this screen is focused and the app is visible.
  useFocusEffect(
    useCallback(() => {
      if (pollMs === null) return
      void run(false)
      const t = setInterval(() => {
        if (AppState.currentState === 'active') void run(false)
      }, pollMs)
      const sub = AppState.addEventListener('change', (s) => s === 'active' && void run(false))
      return () => {
        clearInterval(t)
        sub.remove()
      }
    }, [pollMs, run]),
  )

  return {
    data: state.data,
    error: state.error,
    stale: state.stale,
    fetchedAt: state.at,
    loading: state.loading,
    refreshing,
    refresh: () => void run(true),
  }
}
