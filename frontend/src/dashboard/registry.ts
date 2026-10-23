import type { DashboardModule } from './module'

// Every src/modules/<name>/index.tsx default-exports a DashboardModule.
const found = import.meta.glob<{ default: DashboardModule }>('../modules/*/index.tsx', { eager: true })

export const MODULES: DashboardModule[] = Object.values(found)
  .map((m) => m.default)
  .sort((a, b) => a.order - b.order)
