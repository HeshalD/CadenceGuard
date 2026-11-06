import { useState } from 'react'
import { api } from '../../lib/api'
import { useResource } from '../../lib/useResource'
import { AlertRow } from '../../ui/AlertRow'
import { Chip, ChipRow, Empty, ErrorView, Loading, Screen, Title } from '../../ui/components'

export default function Alerts() {
  const [filter, setFilter] = useState<'active' | 'resolved'>('active')
  const alerts = useResource(() => api.alerts(filter), `alerts:${filter}`)
  const list = alerts.data ?? []
  return (
    <Screen resource={alerts}>
      <Title sub="Sensor problems and rule alerts">Alerts</Title>
      <ChipRow>
        <Chip label="Active" selected={filter === 'active'} onPress={() => setFilter('active')} />
        <Chip label="Resolved" selected={filter === 'resolved'} onPress={() => setFilter('resolved')} />
      </ChipRow>
      <ErrorView resource={alerts} />
      {alerts.loading && !alerts.data ? <Loading /> : null}
      {list.map((a) => (
        <AlertRow key={a.id} a={a} />
      ))}
      {!alerts.loading && !alerts.error && list.length === 0 ? (
        <Empty>{filter === 'active' ? 'No active alerts. Everything looks fine.' : 'Nothing resolved recently.'}</Empty>
      ) : null}
    </Screen>
  )
}
