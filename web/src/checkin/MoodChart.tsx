import { useEffect, useMemo, useState } from 'react'

import { api, unwrap, type CheckIn } from '../api/client'
import TimeChart, { type Series } from '../charts/TimeChart'

const DAY = 86_400_000
const PERIODS = [14, 30, 90] as const
const WORDS: Record<string, string[]> = {
  mood: ['Very low', 'Low', 'Okay', 'Good', 'Very good'],
  energy: ['Drained', 'Low', 'Okay', 'Good', 'Full'],
}
const dayFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const momentFormat = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})

function describe(key: string, value: number) {
  const word = WORDS[key]?.[value - 1]
  return word ? `${value} · ${word}` : String(value)
}

/**
 * Mood and energy over the last weeks (plan v2 section 9.2). Each check-in is a point; a day
 * without one is simply not there, and nothing on the chart counts check-ins or days
 * (rule 17). `refresh` changes when a check-in has just been saved.
 */
export default function MoodChart({ refresh = 0 }: { refresh?: number }) {
  const [days, setDays] = useState<(typeof PERIODS)[number]>(30)
  const [rows, setRows] = useState<CheckIn[] | null>(null)
  const [failed, setFailed] = useState(false)
  // The period ends now; it is fixed for one load so the axis does not creep.
  const [to, setTo] = useState(() => new Date())
  const from = useMemo(() => new Date(to.getTime() - days * DAY), [to, days])

  useEffect(() => {
    let cancelled = false
    const until = new Date()
    api
      .GET('/api/v1/check-ins', {
        params: { query: { since: new Date(until.getTime() - days * DAY).toISOString(), limit: 1000 } },
      })
      .then((result) => {
        if (cancelled) return
        setRows(unwrap(result).check_ins)
        setTo(until)
        setFailed(false)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [days, refresh])

  const series: Series[] = useMemo(() => {
    const ordered = [...(rows ?? [])].sort((a, b) => a.at.localeCompare(b.at))
    const points = (key: 'mood' | 'energy') => ordered.map((row) => ({ at: new Date(row.at), value: row[key] }))
    return [
      { key: 'energy', name: 'Energy', color: 'var(--chart-2)', marker: 'square', points: points('energy') },
      // Drawn last, so mood sits on top where the two meet.
      { key: 'mood', name: 'Mood', color: 'var(--chart-1)', marker: 'circle', points: points('mood') },
    ]
  }, [rows])

  return (
    <section className="mood-chart" aria-labelledby="mood-chart-title">
      <div className="mood-chart-head">
        <h2 id="mood-chart-title">Mood and energy</h2>
        <div className="mood-chart-periods" role="group" aria-label="Period">
          {PERIODS.map((period) => (
            <button
              key={period}
              type="button"
              className={period === days ? 'chip chosen' : 'chip'}
              aria-pressed={period === days}
              onClick={() => setDays(period)}
            >
              {period} days
            </button>
          ))}
        </div>
      </div>
      {failed && (
        <p role="alert" className="error">
          Could not load your check-ins.
        </p>
      )}
      {rows?.length === 0 ? (
        <p className="muted">Nothing checked in during this period.</p>
      ) : (
        rows && (
          <>
            <TimeChart
              label={`Mood and energy from ${dayFormat.format(from)} to ${dayFormat.format(to)}, each from 1 (lowest) to 5 (highest). The values are in the table below.`}
              series={series}
              from={from}
              to={to}
              ticks={[1, 2, 3, 4, 5]}
              describe={describe}
            />
            <details className="mood-chart-table">
              <summary>As a table</summary>
              <table>
                <thead>
                  <tr>
                    <th scope="col">When</th>
                    <th scope="col">Mood</th>
                    <th scope="col">Energy</th>
                    <th scope="col">Sleep</th>
                    <th scope="col">Tags</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <th scope="row">{momentFormat.format(new Date(row.at))}</th>
                      <td>{row.mood}</td>
                      <td>{row.energy}</td>
                      <td>{row.sleep_hours == null ? '' : `${row.sleep_hours} h`}</td>
                      <td>{row.tags.join(', ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          </>
        )
      )}
    </section>
  )
}
