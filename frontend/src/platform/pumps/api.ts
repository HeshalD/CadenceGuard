import { AuthApiError, errorMessage } from '../auth/api'
import type { DiscoveredPump, Pump, Rule, RuleInput } from './types'

const JSON_HEADERS = { 'Content-Type': 'application/json', Accept: 'application/json' }

export async function send<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, { headers: { Accept: 'application/json' }, ...init })
  } catch {
    throw new AuthApiError(0, 'Cannot reach the CadenceGuard server.')
  }
  if (!res.ok) throw new AuthApiError(res.status, await errorMessage(res))
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T)
}

export const body = (method: string, data: unknown): RequestInit => ({
  method,
  headers: JSON_HEADERS,
  body: JSON.stringify(data),
})

export const pumpsApi = {
  list: () => send<Pump[]>('/api/v1/pumps'),
  discovered: () => send<DiscoveredPump[]>('/api/v1/pumps/discovered'),
  create: (p: { pump_id: string; name: string; site?: string | null; description?: string | null }) =>
    send<Pump>('/api/v1/pumps', body('POST', p)),
  update: (id: string, patch: Partial<Pick<Pump, 'name' | 'site' | 'description' | 'is_active'>>) =>
    send<Pump>(`/api/v1/pumps/${id}`, body('PATCH', patch)),
  remove: (id: string) => send<void>(`/api/v1/pumps/${id}`, { method: 'DELETE' }),
}

export const rulesApi = {
  list: () => send<Rule[]>('/api/v1/alerts/rules'),
  create: (r: RuleInput) => send<Rule>('/api/v1/alerts/rules', body('POST', r)),
  update: (id: string, patch: Partial<RuleInput>) => send<Rule>(`/api/v1/alerts/rules/${id}`, body('PATCH', patch)),
  remove: (id: string) => send<void>(`/api/v1/alerts/rules/${id}`, { method: 'DELETE' }),
}
