/** Mirror backend/app/platform_services/pumps/schemas.py and alerts/schemas.py. Keep in sync. */

export interface Pump {
  id: string
  pump_id: string
  name: string
  site: string | null
  description: string | null
  is_active: boolean
  created_at: string
  updated_at: string
  /** Rules specific to this pump (not counting rules that apply to every pump). */
  rule_count: number
}

export interface DiscoveredPump {
  pump_id: string
  site: string | null
  nodes: string[]
  last_seen: string | null
  is_simulated: boolean
}

export type RuleKind = 'threshold' | 'ml_score'
export type Measurement = 'mech' | 'water' | 'fused_features'
export type Operator = 'gt' | 'gte' | 'lt' | 'lte'
export type Aggregation = 'last' | 'mean' | 'min' | 'max'
export type Severity = 'info' | 'warning' | 'critical'

export interface Rule {
  id: string
  /** The `id` of a registered pump, or null when the rule applies to every pump. */
  pump_id: string | null
  name: string
  description: string | null
  kind: RuleKind
  measurement: Measurement
  field: string
  agg: Aggregation
  window_s: number
  op: Operator
  threshold: number
  severity: Severity
  for_s: number
  cooldown_s: number
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export type RuleInput = Omit<Rule, 'id' | 'created_at' | 'updated_at'>

export const MEASUREMENTS: { value: Measurement; label: string }[] = [
  { value: 'mech', label: 'A1 mechanical' },
  { value: 'water', label: 'A2 water quality' },
  { value: 'fused_features', label: 'B fused features' },
]

export const OPERATORS: { value: Operator; symbol: string; words: string }[] = [
  { value: 'gt', symbol: '>', words: 'is above' },
  { value: 'gte', symbol: '≥', words: 'is at or above' },
  { value: 'lt', symbol: '<', words: 'is below' },
  { value: 'lte', symbol: '≤', words: 'is at or below' },
]

export const AGGREGATIONS: { value: Aggregation; label: string }[] = [
  { value: 'last', label: 'latest value' },
  { value: 'mean', label: 'average' },
  { value: 'max', label: 'highest' },
  { value: 'min', label: 'lowest' },
]

export const SEVERITIES: Severity[] = ['info', 'warning', 'critical']
