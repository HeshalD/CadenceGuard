import { body, send } from '../pumps/api'
import type { AlertItem, AlertSummary, NotificationItem, PumpSensorHealth, Severity, StatusFilter } from './types'

export const alertsApi = {
  list: (status: StatusFilter, severity: Severity | '' = '', pumpId = '') => {
    const q = new URLSearchParams({ status, limit: '200' })
    if (severity) q.set('severity', severity)
    if (pumpId) q.set('pump_id', pumpId)
    return send<AlertItem[]>(`/api/v1/alerts?${q}`)
  },
  summary: () => send<AlertSummary>('/api/v1/alerts/summary'),
  sensors: (pumpId: string) => send<PumpSensorHealth>(`/api/v1/alerts/pumps/${pumpId}/sensors`),
  acknowledge: (id: string) => send<AlertItem>(`/api/v1/alerts/${id}/acknowledge`, { method: 'POST' }),
  resolve: (id: string) => send<AlertItem>(`/api/v1/alerts/${id}/resolve`, { method: 'POST' }),
}

export const notificationsApi = {
  list: (limit = 12) => send<NotificationItem[]>(`/api/v1/notifications?limit=${limit}`),
  unread: () => send<{ unread: number }>('/api/v1/notifications/unread-count'),
  markRead: (ids: string[]) => send<{ unread: number }>('/api/v1/notifications/read', body('POST', { ids })),
  markAllRead: () => send<{ unread: number }>('/api/v1/notifications/read', body('POST', { all: true })),
}
