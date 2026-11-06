/** Mirrors the server API schemas (the schemas.py files under backend/app/platform_services). Keep in sync. */

export type Role = 'viewer' | 'operator' | 'admin'
export type Severity = 'info' | 'warning' | 'critical'
export type AlertStatus = 'open' | 'acknowledged' | 'resolved'

export interface User {
  id: string
  email: string
  full_name: string
  role: Role
  is_active: boolean
}

export interface SessionResponse {
  access_token: string
  expires_in: number
  refresh_token: string | null
  refresh_expires_in: number | null
  user: User
}

export interface Pump {
  id: string
  pump_id: string
  name: string
  site: string | null
  description: string | null
  is_active: boolean
  rule_count: number
}

export interface AlertItem {
  id: string
  pump_id: string | null
  pump_code: string | null
  pump_name: string | null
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

export interface DeviceSession {
  id: string
  client: 'web' | 'mobile'
  device_name: string | null
  user_agent: string | null
  started_at: string
  last_used_at: string
  current: boolean
}

export interface LatestValue {
  value: number | boolean | string
  time: string
  age_s: number
}

export interface LatestOut {
  pump_id: string
  generated_at: string
  nodes: Record<string, { fields: Record<string, LatestValue> }>
  derived: Record<string, { value: number | null; unit: string; age_s: number | null }>
}

export interface SeriesOut {
  fields: string[]
  series: Record<string, { t: string; v: number }[]>
}
