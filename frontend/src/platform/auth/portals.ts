import type { Role } from './types'

/** The three sign-in pages. Each admits only accounts with exactly that role (the server enforces it). */
export interface Portal {
  role: Role
  path: string
  name: string
  blurb: string
}

export const PORTALS: Record<Role, Portal> = {
  viewer: { role: 'viewer', path: '/user', name: 'Viewer', blurb: 'Watch live pump monitoring.' },
  operator: {
    role: 'operator',
    path: '/operator',
    name: 'Operator',
    blurb: 'Monitor pumps and respond to alerts.',
  },
  admin: { role: 'admin', path: '/admin', name: 'Administrator', blurb: 'Manage users, pumps and alert rules.' },
}

export const PORTAL_LIST: Portal[] = [PORTALS.viewer, PORTALS.operator, PORTALS.admin]

export const portalPath = (role: Role): string => PORTALS[role].path

// Remembering which page someone last signed in through lets an expired session send them back to the
// right one. It stores only a role name, never anything secret.
const KEY = 'cg_portal'

export function rememberPortal(role: Role): void {
  try {
    localStorage.setItem(KEY, role)
  } catch {
    /* storage unavailable (private mode): the default page is fine */
  }
}

export function lastPortalPath(): string {
  try {
    const role = localStorage.getItem(KEY)
    if (role && role in PORTALS) return PORTALS[role as Role].path
  } catch {
    /* ignore */
  }
  return PORTALS.viewer.path
}
