import type { DashboardModule } from '../../dashboard/module'
import NodeQuality from '../../dashboard/components/NodeQuality'
import Charts from './Charts'
import Overview from './Overview'

const module: DashboardModule = {
  id: 'a2-water-quality',
  code: 'A2',
  label: 'Water quality',
  title: 'Water quality sensing layer',
  summary: 'pH, turbidity, TDS / conductivity and flow, with the node’s validity and calibration flags.',
  order: 20,
  pages: [
    { path: '', label: 'Overview', element: <Overview /> },
    { path: 'charts', label: 'Charts', element: <Charts /> },
    { path: 'quality', label: 'Data quality', element: <NodeQuality node="a2" /> },
  ],
}

export default module
