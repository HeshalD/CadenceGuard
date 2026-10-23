import type { ReactNode } from 'react'
import type { DashboardState } from './context'

/**
 * The contract every dashboard component module follows.
 *
 * A component (A1, A2, B, C...) lives in `src/modules/<name>/index.tsx` and
 * default-exports one of these. The dashboard shell discovers modules with
 * `import.meta.glob`, so adding a component needs no edits to the shell:
 * drop in a folder with an `index.tsx`.
 */
export interface DashboardPage {
  /** URL segment under the module; '' is the module's landing page. */
  path: string
  label: string
  element: ReactNode
}

export interface DashboardModule {
  /** URL segment: /dashboard/<id>. */
  id: string
  /** Short code shown in the top navigation: A1, A2, B, C. */
  code: string
  /** Name shown beside the code. */
  label: string
  /** Heading for the module's pages. */
  title: string
  /** One sentence on what this component does. */
  summary: string
  /** Sort position in the navigation. */
  order: number
  pages: DashboardPage[]
  /** Hide the module (e.g. its data source isn't readable). Defaults to always available. */
  isAvailable?: (ctx: DashboardState) => boolean
}
