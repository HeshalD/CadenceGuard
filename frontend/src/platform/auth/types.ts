export type Role = 'viewer' | 'operator' | 'admin'

export const ROLES: Role[] = ['viewer', 'operator', 'admin']

/** Mirrors backend/app/platform_services/auth/schemas.py (UserOut). Keep in sync. */
export interface AuthUser {
  id: string
  email: string
  full_name: string
  role: Role
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

/** Mirrors SessionOut. The refresh token is an httpOnly cookie and never appears here. */
export interface SessionResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}
