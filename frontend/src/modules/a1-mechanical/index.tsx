import type { DashboardModule } from '../../dashboard/module'
import NodeQuality from '../../dashboard/components/NodeQuality'
import Charts from './Charts'
import Overview from './Overview'

const module: DashboardModule = {
  id: 'a1-mechanical',
  code: 'A1',
  label: 'Mechanical',
  title: 'Mechanical IoT sensor layer',
  summary: 'Vibration, acoustic emission, microphone, motor current and temperature from the pump-side ESP32.',
  order: 10,
  pages: [
    { path: '', label: 'Overview', element: <Overview /> },
    { path: 'charts', label: 'Charts', element: <Charts /> },
    { path: 'quality', label: 'Data quality', element: <NodeQuality node="a1" /> },
  ],
}

export default module
