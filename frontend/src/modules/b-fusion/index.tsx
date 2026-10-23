import type { DashboardModule } from '../../dashboard/module'
import HealthIndices from './HealthIndices'

const module: DashboardModule = {
  id: 'b-fusion',
  code: 'B',
  label: 'Fusion',
  title: 'Data fusion & feature engineering',
  summary: 'Pump and water stress indices and fused features written by Component B.',
  order: 30,
  // Hidden until the fused_features bucket is readable with the dashboard's token.
  isAvailable: (ctx) => ctx.health.data?.fused_bucket_readable ?? false,
  pages: [{ path: '', label: 'Health indices', element: <HealthIndices /> }],
}

export default module
