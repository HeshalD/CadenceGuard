/** Mirror backend/app/platform_services/alerts/schemas.py and notifications/schemas.py. Keep in sync. */

export type Severity = 'info' | 'warning' | 'critical'
export type AlertStatus = 'open' | 'acknowledged' | 'resolved'

export interface AlertItem {
  id: string
  pump_id: string | null
  /** The InfluxDB pump_id tag. */
  pump_code: string | null
  pump_name: string | null
  rule_id: string | null
  source: 'sensor' | 'rule' | 'system'
  code: string
  sensor: string | null
  severity: Severity
  title: string
  message: string
  value: number | null
  status: AlertStatus
  opened_at: string
  last_seen_at: string
  occurrences: number
  acknowledged_at: string | null
  acknowledged_by: string | null
  resolved_at: string | null
  resolved_by: string | null
  resolved_reason: 'auto' | 'manual' | null
}

export interface AlertSummary {
  critical: number
  warning: number
  info: number
  total: number
  /** Active alerts nobody has acknowledged yet. */
  unacknowledged: number
}

export interface EngineStatus {
  alive: boolean
  last_beat_at: string | null
  age_s: number | null
  detail: string | null
}

export type SensorStatus = 'ok' | Severity

export interface SensorHealth {
  key: string
  label: string
  node: 'a1' | 'a2'
  unit: string
  status: SensorStatus
  alerts: AlertItem[]
}

export interface PumpSensorHealth {
  pump_id: string
  pump_code: string
  pump_name: string
  engine: EngineStatus
  sensors: SensorHealth[]
  /** Rule alerts and anything not tied to one sensor. */
  other_alerts: AlertItem[]
}

export interface NotificationItem {
  id: string
  event: 'opened' | 'resolved'
  created_at: string
  read_at: string | null
  alert: {
    id: string
    title: string
    message: string
    severity: Severity
    status: AlertStatus
    pump_name: string | null
  }
}

export type StatusFilter = 'active' | 'resolved' | 'all'
