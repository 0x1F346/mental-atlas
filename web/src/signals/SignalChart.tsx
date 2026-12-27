import { scaleLinear } from 'd3-scale'
import { useEffect, useMemo, useState } from 'react'

import { api, unwrap, type SignalPoint, type SignalSeries } from '../api/client'
import TimeChart, { type ChartMarker, type Series } from '../charts/TimeChart'
import { formatWhen } from '../therapy/labels'
import { valueLine } from './labels'

const DAY = 86_400_000
const dayFormat = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' })

/** Days back from now, or null for everything the series holds. */
export type Period = number | null

interface Props {
  series: SignalSeries
  period: Period
  // Changes when a value was saved or a file read.
  version: number
  // A window given from outside, so several charts share one time axis.
  span?: { from: Date; to: Date }
  // Dated things to mark on the chart, such as changes to what the owner takes.
  markers?: ChartMarker[]
  /** On its own page the measure is named above, and its values are listed beneath. */
  alone?: boolean
}

interface Loaded {
  values: SignalPoint[]
  from: Date
  to: Date
}

/** The window a chart covers: the period up to now, or the whole of the series. */
function windowOf(series: SignalSeries, period: Period): { from: Date; to: Date } {
  const to = new Date()
  if (period !== null) return { from: new Date(to.getTime() - period * DAY), to }
  const first = series.first_at ? new Date(series.first_at) : to
  const last = series.last_at ? new Date(series.last_at) : to
  // A little air on both sides, so the first and last values are not on the frame.
  return { from: new Date(first.getTime() - DAY), to: new Date(last.getTime() + DAY) }
}

/** A value axis that holds every value: both ends and the ticks between. */
export function axisTicks(values: number[]): number[] {
  if (values.length === 0) return [0, 1]
  let low = Math.min(...values)
  let high = Math.max(...values)
  if (low === high) {
    low -= 1
    high += 1
  }
  const scale = scaleLinear().domain([low, high]).nice(4)
  const [start = low, end = high] = scale.domain()
  return [...new Set([start, ...scale.ticks(4), end])].sort((a, b) => a - b)
}

/**
 * One series over time (plan v2 section 9.6), drawn by the app's one chart. It shows
 * the values and says nothing about them: no average, no target, no good or bad.
 */
export default function SignalChart({ series, period, version, span, markers, alone = false }: Props) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [failed, setFailed] = useState(false)
  const { key, first_at: firstAt, last_at: lastAt } = series

  useEffect(() => {
    let cancelled = false
    const { from, to } = span ?? windowOf({ first_at: firstAt, last_at: lastAt } as SignalSeries, period)
    api
      .GET('/api/v1/signals/{key}', {
        params: { path: { key }, query: { since: from.toISOString(), until: to.toISOString() } },
      })
      .then((result) => {
        if (cancelled) return
        setLoaded({ values: unwrap(result).values, from, to })
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [key, firstAt, lastAt, period, version, span])

  const drawn: Series[] = useMemo(
    () => [
      {
        key,
        name: series.name,
        color: 'var(--chart-1)',
        marker: 'circle',
        points: (loaded?.values ?? []).map((point) => ({ at: new Date(point.at), value: point.value })),
      },
    ],
    [key, series.name, loaded],
  )
  const ticks = useMemo(() => axisTicks((loaded?.values ?? []).map((point) => point.value)), [loaded])
  const title = `signal-chart-${key}`

  return (
    <section className="signal-chart" aria-labelledby={title}>
      <h3 id={title} className={alone ? 'visually-hidden' : undefined}>
        {series.name}
        {series.unit && <span className="muted"> · {series.unit}</span>}
      </h3>
      {failed && (
        <p role="alert" className="error">
          Could not load these values.
        </p>
      )}
      {loaded?.values.length === 0 ? (
        <p className="muted">No values in this period.</p>
      ) : (
        loaded && (
          <>
            <TimeChart
              label={`${series.name} from ${dayFormat.format(loaded.from)} to ${dayFormat.format(loaded.to)}${series.unit ? `, in ${series.unit}` : ''}. The values are ${alone ? 'listed' : 'in the table'} below.`}
              series={drawn}
              from={loaded.from}
              to={loaded.to}
              ticks={ticks}
              describe={(_, value) => valueLine(value, series.unit)}
              height={alone ? 240 : 180}
              markers={markers}
            />
            {!alone && <details className="mood-chart-table">
              <summary>As a table</summary>
              <table>
                <thead>
                  <tr>
                    <th scope="col">When</th>
                    <th scope="col">{series.name}</th>
                  </tr>
                </thead>
                <tbody>
                  {loaded.values.map((point) => (
                    <tr key={point.id}>
                      <th scope="row">{formatWhen(point.at)}</th>
                      <td>{valueLine(point.value, series.unit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>}
          </>
        )
      )}
    </section>
  )
}
