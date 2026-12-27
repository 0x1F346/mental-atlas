import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type SignalPoint, type SignalSeries } from '../api/client'
import { latestLine, numberLine } from './labels'

/** How many of the latest values the small line is drawn from. */
const LATEST = 30
const WIDE = 200
const TALL = 40

/** The line through some values, oldest first, across a box. It has no axis and says nothing. */
export function sparkPath(values: SignalPoint[]): string {
  const times = values.map((point) => new Date(point.at).getTime())
  const first = times[0] ?? 0
  const span = (times.at(-1) ?? 0) - first || 1
  const low = Math.min(...values.map((point) => point.value))
  const range = Math.max(...values.map((point) => point.value)) - low
  return values
    .map((point, index) => {
      const x = (((times[index] ?? first) - first) / span) * WIDE
      const y = range === 0 ? TALL / 2 : TALL - ((point.value - low) / range) * TALL
      return `${index === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`
    })
    .join(' ')
}

/** One measure: its latest value, when that was, and the line its last values make. */
export default function SignalCard({ series, version }: { series: SignalSeries; version: number }) {
  const [values, setValues] = useState<SignalPoint[] | null>(null)
  const { key } = series
  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/signals/{key}', { params: { path: { key }, query: { limit: LATEST } } })
      .then((result) => !cancelled && setValues(unwrap(result).values))
      .catch(() => !cancelled && setValues([]))
    return () => {
      cancelled = true
    }
  }, [key, version])

  const latest = values?.at(-1)
  return (
    <Link to={`/signals/${key}`} className="signal-card">
      <span className="signal-card-head">
        <span className="signal-card-name">{series.name}</span>
        {latest && <span className="signal-card-when">{latestLine(latest.at)}</span>}
      </span>
      {latest ? (
        <BigValue value={latest.value} unit={series.unit} />
      ) : (
        values && <span className="muted">No values yet</span>
      )}
      {values && values.length > 1 && (
        <svg className="sparkline" viewBox={`0 0 ${WIDE} ${TALL}`} preserveAspectRatio="none" aria-hidden="true">
          <path d={sparkPath(values)} />
        </svg>
      )}
    </Link>
  )
}

export function BigValue({ value, unit }: { value: number; unit: string }) {
  return (
    <span className="signal-value-big">
      {numberLine(value)}
      {unit && <small> {unit}</small>}
    </span>
  )
}
