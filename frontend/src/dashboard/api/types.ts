// Mirrors backend/app/platform_services/monitoring/schemas.py. Keep in sync.

export type NodeState = 'online' | 'stale' | 'offline'
export type Scalar = boolean | number | string
export type Measurement = 'mech' | 'water'

export interface HealthOut {
  api: 'ok'
  influx_reachable: boolean
  influx_authorized: boolean | null
  pumps_bucket_readable: boolean
  fused_bucket_readable: boolean
  detail: string | null
  checked_at: string
}

export interface PumpOut {
  pump_id: string
  site: string | null
  is_simulated: boolean
  nodes: string[]
  last_seen: string | null
}

export interface PumpsOut {
  pumps: PumpOut[]
}

export interface FieldsOut {
  measurement: string
  pump_id: string
  lookback: string
  fields: string[]
}

export interface LatestValue {
  value: Scalar
  time: string
  age_s: number
}

export interface NodeLatest {
  node: string
  measurement: string
  last_seen: string | null
  age_s: number | null
  fields: Record<string, LatestValue>
}

export interface DerivedValue {
  value: number | null
  time: string | null
  age_s: number | null
  unit: string
  source: string
  note: string | null
}

export interface LatestOut {
  pump_id: string
  is_simulated: boolean
  generated_at: string
  nodes: Record<string, NodeLatest>
  derived: Record<string, DerivedValue>
}

export interface NodeStatus {
  node: string
  measurement: string
  last_seen: string | null
  age_s: number | null
  state: NodeState
  messages_10m: number
  expected_10m: number
}

export interface StatusOut {
  pump_id: string
  is_simulated: boolean
  generated_at: string
  overall: 'online' | 'degraded' | 'offline'
  nodes: Record<string, NodeStatus>
}

export interface Point {
  t: string
  v: number
}

export interface SeriesOut {
  measurement: string
  pump_id: string
  start: string
  stop: string
  window: string
  window_s: number
  fields: string[]
  series: Record<string, Point[]>
}

export interface Gap {
  start: string
  end: string
  duration_s: number
  kind: 'between' | 'before_first' | 'since_last' | 'no_data'
}

export interface RateBin {
  t: string
  count: number
}

export interface NodeQuality {
  node: string
  measurement: string
  received: number
  expected: number
  completeness_pct: number
  first_seen: string | null
  last_seen: string | null
  longest_gap: Gap | null
  gaps: Gap[]
  gap_count: number
  rate: RateBin[]
}

export interface FlagQuality {
  field: string
  sensor: string
  kind: 'valid' | 'calibrated'
  reported: number
  true_count: number
  true_pct: number | null
  missing: number
}

export interface QualityOut {
  pump_id: string
  is_simulated: boolean
  start: string
  stop: string
  cadence_s: number
  gap_threshold_s: number
  rate_bin_s: number
  expected_per_bin: number
  nodes: Record<string, NodeQuality>
  flags: FlagQuality[]
}

export interface FusedField {
  name: string
  type: 'number' | 'bool' | 'string'
}

export interface FusedFieldsOut {
  pump_id: string
  fields: FusedField[]
}

export interface FusedLatestOut {
  pump_id: string
  generated_at: string
  data_sources: string[]
  feature_versions: string[]
  fields: Record<string, LatestValue>
}

export interface FieldMeta {
  family: string
  label: string
  unit: string
  description: string
  measurement: string
  axis: string | null
  derived: boolean
}

export interface FeaturesMetaOut {
  families: Record<string, { label: string; measurement: string }>
  fields: Record<string, FieldMeta>
}
