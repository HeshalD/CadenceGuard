import { get, send } from './http'
import type {
  AlertItem,
  AlertSummary,
  DeviceSession,
  LatestOut,
  NotificationItem,
  Pump,
  PumpSensorHealth,
  SeriesOut,
} from './types'

export const paths = {
  pumps: '/api/v1/pumps',
  summary: '/api/v1/alerts/summary',
  alerts: (status: 'active' | 'resolved') => `/api/v1/alerts?status=${status}&limit=100`,
  alert: (id: string) => `/api/v1/alerts/${id}`,
  sensors: (pumpUuid: string) => `/api/v1/alerts/pumps/${pumpUuid}/sensors`,
  notifications: '/api/v1/notifications?limit=50',
  unread: '/api/v1/notifications/unread-count',
  sessions: '/api/v1/auth/sessions',
  latest: (pumpCode: string) => `/api/v1/monitoring/latest?pump_id=${encodeURIComponent(pumpCode)}`,
  series: (measurement: string, pumpCode: string, field: string, start: string) =>
    `/api/v1/monitoring/series?measurement=${measurement}&pump_id=${encodeURIComponent(pumpCode)}` +
    `&fields=${encodeURIComponent(field)}&start=${start}&window=auto`,
}

export const api = {
  pumps: () => get<Pump[]>(paths.pumps),
  summary: () => get<AlertSummary>(paths.summary),
  alerts: (status: 'active' | 'resolved') => get<AlertItem[]>(paths.alerts(status)),
  alert: (id: string) => get<AlertItem>(paths.alert(id)),
  sensors: (pumpUuid: string) => get<PumpSensorHealth>(paths.sensors(pumpUuid)),
  latest: (pumpCode: string) => get<LatestOut>(paths.latest(pumpCode)),
  series: (measurement: string, pumpCode: string, field: string, start: string) =>
    get<SeriesOut>(paths.series(measurement, pumpCode, field, start)),
  notifications: () => get<NotificationItem[]>(paths.notifications),
  unread: () => get<{ unread: number }>(paths.unread),
  sessions: () => get<DeviceSession[]>(paths.sessions),

  acknowledge: (id: string) => send<AlertItem>(`/api/v1/alerts/${id}/acknowledge`, 'POST'),
  resolve: (id: string) => send<AlertItem>(`/api/v1/alerts/${id}/resolve`, 'POST'),
  markRead: (ids: string[]) => send<{ unread: number }>('/api/v1/notifications/read', 'POST', { ids }),
  markAllRead: () => send<{ unread: number }>('/api/v1/notifications/read', 'POST', { all: true }),
  registerDevice: (token: string, platform: 'ios' | 'android') =>
    send<void>('/api/v1/notifications/devices', 'POST', { token, platform }),
  endSession: (id: string) => send<void>(`/api/v1/auth/sessions/${id}`, 'DELETE'),
}
