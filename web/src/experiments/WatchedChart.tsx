import { useEffect, useMemo, useState } from 'react'

import { api, unwrap, type Watched } from '../api/client'
import TimeChart, { type Series } from '../charts/TimeChart'
import { axisTicks } from '../signals/SignalChart'
import { valueLine } from '../signals/labels'
import { formatWhen } from '../therapy/labels'

const dayFormat = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' })

/**
 * What an experiment watched, over its days, drawn by the app's one chart. It shows
 * the values and says nothing about them: no average, no before and after, no verdict.
 */
export default function WatchedChart({ experimentId }: { experimentId: string }) {
  const [watched, setWatched] = useState<Watched | null | undefined>(undefined)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/experiments/{experiment_id}/watched', { params: { path: { experiment_id: experimentId } } })
      .then((result) => !cancelled && setWatched(unwrap(result) ?? null))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [experimentId])

  const drawn: Series[] = useMemo(
    () =>
      watched
        ? [
            {
              key: watched.key,
              name: watched.name,
              color: 'var(--chart-1)',
              marker: 'circle',
              points: watched.values.map((point) => ({ at: new Date(point.at), value: point.value })),
            },
          ]
        : [],
    [watched],
  )
  const ticks = useMemo(() => axisTicks((watched?.values ?? []).map((point) => point.value)), [watched])

  if (failed) {
    return (
      <p role="alert" className="error">
        Could not load what was watched.
      </p>
    )
  }
  if (watched === undefined) return null
  if (watched === null) return <p className="muted">This experiment watches nothing.</p>
  if (!watched.found) return <p className="muted">The series this experiment watched is no longer there.</p>
  const from = new Date(watched.since)
  const to = new Date(watched.until)
  return (
    <section className="signal-chart" aria-labelledby="experiment-chart-heading">
      <h2 id="experiment-chart-heading">
        {watched.name}
        {watched.unit && <span className="muted"> · {watched.unit}</span>}
      </h2>
      {watched.values.length === 0 ? (
        <p className="muted">No values in these days yet.</p>
      ) : (
        <>
          <TimeChart
            label={`${watched.name} from ${dayFormat.format(from)} to ${dayFormat.format(new Date(to.getTime() - 1))}${watched.unit ? `, in ${watched.unit}` : ''}. The values are in the table below.`}
            series={drawn}
            from={from}
            to={to}
            ticks={ticks}
            describe={(_, value) => valueLine(value, watched.unit)}
            height={200}
          />
          <details className="mood-chart-table">
            <summary>As a table</summary>
            <table>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">{watched.name}</th>
                </tr>
              </thead>
              <tbody>
                {watched.values.map((point) => (
                  <tr key={point.at}>
                    <th scope="row">{formatWhen(point.at)}</th>
                    <td>{valueLine(point.value, watched.unit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  )
}
