import type { Point, SeriesOut } from '../api/types'
import { formatAge, formatValue } from '../lib/data'
import { Sparkline } from './charts'
import { Badge } from './ui'

export interface CardData {
  label: string
  unit: string
  description: string
  value: number | null
  ageS: number | null
  points: Point[]
  series?: SeriesOut
  badges: ('uncal' | 'na' | 'derived')[]
  note?: string
}

export function StatCard({ c }: { c: CardData }) {
  const na = c.value === null
  return (
    <article className={`db-card${na ? ' db-card--na' : ''}`} title={c.description}>
      <header className="db-card__head">
        <h3>{c.label}</h3>
        <div className="db-card__badges">
          {c.badges.map((b) => (
            <Badge key={b} kind={b} />
          ))}
        </div>
      </header>
      <p className="db-card__value">
        {na ? 'n/a' : formatValue(c.value, '')}
        {!na && c.unit && <span className="db-card__unit">{c.unit}</span>}
      </p>
      <p className="db-card__meta">
        {na ? c.note : formatAge(c.ageS)}
        {!na && c.note ? ` · ${c.note}` : ''}
      </p>
      {c.series && <Sparkline points={c.points} windowS={c.series.window_s} start={c.series.start} stop={c.series.stop} />}
    </article>
  )
}
