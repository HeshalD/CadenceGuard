import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from './api/client'
import { useApi } from './api/useApi'
import { Ctx, type DashboardState } from './context'
import { RANGES, REFRESH_MS } from './lib/data'

export function DashboardProvider({ children }: { children: ReactNode }) {
  const [params, setParams] = useSearchParams()
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [tick, setTick] = useState(0)

  // Auto-refresh every 30 s, paused while the tab is hidden.
  useEffect(() => {
    if (!autoRefresh) return
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') setTick((n) => n + 1)
    }, REFRESH_MS)
    return () => clearInterval(id)
  }, [autoRefresh])

  const health = useApi('health', (s) => api.health(s), tick)
  const pumps = useApi('pumps', (s) => api.pumps(s), tick)
  const metaState = useApi('meta', (s) => api.meta(s))

  const list = pumps.data?.pumps ?? []
  const requested = params.get('pump')
  const pumpId = requested && /^[A-Za-z0-9_-]{1,64}$/.test(requested)
    ? requested
    : (list[0]?.pump_id ?? null)
  const pump = list.find((p) => p.pump_id === pumpId)
  const range = RANGES.find((r) => r.key === params.get('range')) ?? RANGES[1]

  const status = useApi(pumpId ? `status:${pumpId}` : null, (s) => api.status(pumpId!, s), tick)

  const value = useMemo<DashboardState>(() => {
    const update = (k: string, v: string) => {
      const next = new URLSearchParams(params)
      next.set(k, v)
      setParams(next, { replace: true })
    }
    const meta = metaState.data
    return {
      pumpId,
      pump,
      setPumpId: (id) => update('pump', id),
      range,
      setRangeKey: (key) => update('range', key),
      autoRefresh,
      setAutoRefresh,
      tick,
      refreshNow: () => setTick((n) => n + 1),
      pumps,
      health,
      status,
      meta,
      fieldMeta: (name) => meta?.fields[name],
    }
  }, [pumpId, pump, range, autoRefresh, tick, pumps, health, status, metaState.data, params, setParams])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
