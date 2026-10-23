import { createContext, useContext } from 'react'
import type { FeaturesMetaOut, FieldMeta, HealthOut, PumpOut, StatusOut } from './api/types'
import type { ApiState } from './api/useApi'
import type { RangeOption } from './lib/data'

export interface DashboardState {
  pumpId: string | null
  pump: PumpOut | undefined
  setPumpId: (id: string) => void
  range: RangeOption
  setRangeKey: (key: string) => void
  autoRefresh: boolean
  setAutoRefresh: (on: boolean) => void
  tick: number
  refreshNow: () => void
  pumps: ApiState<{ pumps: PumpOut[] }>
  health: ApiState<HealthOut>
  status: ApiState<StatusOut>
  meta: FeaturesMetaOut | undefined
  fieldMeta: (name: string) => FieldMeta | undefined
}

export const Ctx = createContext<DashboardState | null>(null)

export function useDashboard(): DashboardState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useDashboard outside DashboardProvider')
  return v
}
