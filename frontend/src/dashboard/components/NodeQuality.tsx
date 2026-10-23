import { useDashboard } from '../context'
import { api } from '../api/client'
import type { Gap, QualityOut } from '../api/types'
import { useApi } from '../api/useApi'
import { downloadText, formatDuration, formatTime } from '../lib/data'
import { RateChart } from './charts'
import { ErrorBox, Panel, Spinner } from './ui'

const NODE_LABEL: Record<string, string> = { a1: 'A1 · Mechanical', a2: 'A2 · Water' }
const GAP_KIND: Record<Gap['kind'], string> = {
  between: 'between messages',
  before_first: 'before first message',
  since_last: 'since last message',
  no_data: 'no data at all',
}

/** Data quality for one node (a1 or a2): completeness, message rate, gaps, and for a2 the sensor flags. */
export default function NodeQuality({ node }: { node: 'a1' | 'a2' }) {
  const { pumpId, range, tick } = useDashboard()
  const q = useApi<QualityOut>(
    pumpId ? `quality:${pumpId}:${range.start}` : null,
    (s) => api.quality(pumpId!, range.start, s),
    tick,
  )
  if (q.loading) return <Spinner label="Checking data quality" />
  if (q.error) return <ErrorBox error={q.error} onRetry={q.reload} />
  const d = q.data
  if (!d) return null
  const nodes = Object.values(d.nodes).filter((n) => n.node === node)
  const flags = node === 'a2' ? d.flags : []

  const csv = () => {
    const lines = ['node,received,expected,completeness_pct,longest_gap_s,gap_count']
    for (const n of nodes) {
      lines.push([n.node, n.received, n.expected, n.completeness_pct, n.longest_gap?.duration_s ?? '', n.gap_count].join(','))
    }
    if (flags.length) lines.push('', 'flag,reported,true_count,true_pct,missing')
    for (const f of flags) lines.push([f.field, f.reported, f.true_count, f.true_pct ?? '', f.missing].join(','))
    downloadText(`cadenceguard_${pumpId}_${node}_quality_${range.key}.csv`, lines.join('\n') + '\n')
  }

  return (
    <div className="db-page">
      <Panel
        title="Messages received"
        subtitle={`Expected one message per node every ${d.cadence_s} s · a gap is more than ${d.gap_threshold_s} s without one`}
        refreshing={q.refreshing}
        onCsv={csv}
        className="db-panel--wide"
      >
        <div className="db-table-wrap">
          <table className="db-table">
            <thead>
              <tr>
                <th>Node</th>
                <th>Received</th>
                <th>Expected</th>
                <th>Completeness</th>
                <th>First / last message</th>
                <th>Longest gap</th>
                <th>Gaps</th>
              </tr>
            </thead>
            <tbody>
              {nodes.map((n) => (
                <tr key={n.node}>
                  <td>{NODE_LABEL[n.node] ?? n.node}</td>
                  <td>{n.received.toLocaleString()}</td>
                  <td>{n.expected.toLocaleString()}</td>
                  <td>
                    <span className="db-meter" style={{ ['--pct' as string]: `${n.completeness_pct}%` }} />
                    {n.completeness_pct}%
                  </td>
                  <td>
                    {formatTime(n.first_seen)} → {formatTime(n.last_seen)}
                  </td>
                  <td>
                    {n.longest_gap ? `${formatDuration(n.longest_gap.duration_s)} (${GAP_KIND[n.longest_gap.kind]})` : 'none'}
                  </td>
                  <td>{n.gap_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="db-grid db-grid--two">
        {nodes.map((n) => (
          <Panel
            key={n.node}
            title={`Message rate · ${NODE_LABEL[n.node] ?? n.node}`}
            subtitle={`Messages per ${formatDuration(d.rate_bin_s)} · dashed line = ${d.expected_per_bin.toFixed(0)} expected`}
            empty={n.received === 0}
            emptyText="No messages in this range"
          >
            <RateChart rate={n.rate} expected={d.expected_per_bin} binS={d.rate_bin_s} start={d.start} stop={d.stop} />
          </Panel>
        ))}
      </div>

      <div className="db-grid db-grid--two">
        {flags.length > 0 && (
          <Panel title="Water sensor flags" subtitle="Share of received A2 messages where each flag was true">
            <div className="db-table-wrap">
              <table className="db-table">
                <thead>
                  <tr>
                    <th>Sensor</th>
                    <th>Flag</th>
                    <th>True</th>
                    <th>Reported in</th>
                    <th>Missing in</th>
                  </tr>
                </thead>
                <tbody>
                  {flags.map((f) => (
                    <tr key={f.field}>
                      <td>{f.sensor}</td>
                      <td>{f.kind}</td>
                      <td className={f.true_pct === null ? 'db-na' : undefined}>
                        {f.true_pct === null ? 'n/a' : `${f.true_pct}%`}
                      </td>
                      <td>{f.reported.toLocaleString()} msgs</td>
                      <td>{f.missing.toLocaleString()} msgs</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
        <Panel title="Gaps" subtitle="Longest first, up to 25" empty={!nodes.some((n) => n.gaps.length)} emptyText="No gaps in this range">
          <div className="db-table-wrap">
            <table className="db-table">
              <thead>
                <tr>
                  <th>From</th>
                  <th>To</th>
                  <th>Length</th>
                  <th>Kind</th>
                </tr>
              </thead>
              <tbody>
                {nodes.flatMap((n) =>
                  n.gaps.map((g) => (
                    <tr key={`${n.node}${g.start}`}>
                      <td>{formatTime(g.start)}</td>
                      <td>{formatTime(g.end)}</td>
                      <td>{formatDuration(g.duration_s)}</td>
                      <td>{GAP_KIND[g.kind]}</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  )
}
