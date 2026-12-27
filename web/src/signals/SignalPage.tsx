import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { api, unwrap, type SignalPoint, type SignalSeries } from '../api/client'
import type { ChartMarker } from '../charts/TimeChart'
import { Icon } from '../icons'
import Dialog from '../shell/Dialog'
import { formatWhen } from '../therapy/labels'
import { regimenMarkers } from '../timeline/labels'
import { latestLine, originLine, spanLine, valueLine } from './labels'
import SignalChart, { type Period } from './SignalChart'
import { BigValue } from './SignalCard'
import { useSaving } from './useSaving'

const PERIODS: { label: string; days: Period }[] = [
  { label: 'Week', days: 7 },
  { label: 'Month', days: 30 },
  { label: '3 months', days: 90 },
  { label: 'Year', days: 365 },
  { label: 'All', days: null },
]
const SHOWN = 8
const DAY = 86_400_000

/** The period a chart opens on: what fits a young measure, and never an empty chart. */
function firstPeriod(series: SignalSeries): Period {
  if (!series.first_at || !series.last_at) return 90
  const age = (iso: string) => (Date.now() - new Date(iso).getTime()) / DAY
  if (age(series.last_at) > 90) return null
  return age(series.first_at) < 30 ? 30 : 90
}

interface Props {
  series: SignalSeries
  version: number
  onChange: () => void
  onAdd: () => void
}

/** One measure on its own: its latest value, its chart, and every value the owner may look over. */
export default function SignalPage({ series, version, onChange, onAdd }: Props) {
  const navigate = useNavigate()
  const { key } = series
  const [period, setPeriod] = useState<Period>(() => firstPeriod(series))
  const [markers, setMarkers] = useState<ChartMarker[]>([])
  const [values, setValues] = useState<SignalPoint[]>([])
  const [limit, setLimit] = useState(SHOWN)
  const [name, setName] = useState(series.name)
  const [unit, setUnit] = useState(series.unit)
  const [removing, setRemoving] = useState(false)
  const { busy, error, run } = useSaving()

  useEffect(() => {
    let cancelled = false
    // One more than is shown, to know whether there are more.
    api
      .GET('/api/v1/signals/{key}', { params: { path: { key }, query: { limit: limit + 1 } } })
      .then((result) => !cancelled && setValues([...unwrap(result).values].reverse()))
      .catch(() => !cancelled && setValues([]))
    return () => {
      cancelled = true
    }
  }, [key, version, limit])

  // Changes to what the owner takes, marked on the chart.
  useEffect(() => {
    let cancelled = false
    const until = new Date()
    const since = new Date(until.getTime() - 5 * 365 * DAY)
    api
      .GET('/api/v1/timeline', {
        params: {
          query: {
            since: since.toISOString(),
            until: until.toISOString(),
            kinds: ['regimen_started', 'regimen_changed', 'regimen_ended'],
          },
        },
      })
      .then((result) => !cancelled && setMarkers(regimenMarkers(unwrap(result).entries)))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  const change = (body: { name?: string; unit?: string; visible?: boolean }) =>
    run(async () => {
      unwrap(await api.PATCH('/api/v1/signals/{key}', { params: { path: { key } }, body }))
      onChange()
    })

  async function removeValue(point: SignalPoint) {
    await run(async () => {
      const answer = await api.DELETE('/api/v1/signals/{key}/points/{point_id}', { params: { path: { key, point_id: point.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
      onChange()
    })
  }

  async function removeAll() {
    const gone = await run(async () => {
      const answer = await api.DELETE('/api/v1/signals/{key}', { params: { path: { key } } })
      if (!answer.response.ok) throw new Error('Could not delete it.')
    })
    setRemoving(false)
    if (!gone) return
    navigate('/signals', { replace: true })
    onChange()
  }

  const latest = values[0]
  return (
    <>
      <p className="journal-back">
        <Link to="/signals">Body signals</Link>
      </p>
      <h1>{series.name}</h1>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {latest ? (
        <p className="signal-now">
          <BigValue value={latest.value} unit={series.unit} />
          <span className="muted">{latestLine(latest.at)}</span>
        </p>
      ) : (
        <p className="muted">No values yet.</p>
      )}
      <div className="signal-ways">
        <button type="button" onClick={onAdd}>
          <Icon name="plus" size={16} /> Add a value
        </button>
        {!series.visible && (
          <button type="button" className="quiet" disabled={busy} onClick={() => change({ visible: true })}>
            Show among your cards
          </button>
        )}
      </div>
      {series.last_at && (
        <>
          <div className="mood-chart-periods" role="group" aria-label="Period">
            {PERIODS.map((one) => (
              <button
                key={one.label}
                type="button"
                className={one.days === period ? 'chip chosen' : 'chip'}
                aria-pressed={one.days === period}
                onClick={() => setPeriod(one.days)}
              >
                {one.label}
              </button>
            ))}
          </div>
          <SignalChart alone series={series} period={period} version={version} markers={markers} />
        </>
      )}
      {values.length > 0 && (
        <section aria-labelledby="signal-values-heading" className="signal-more">
          <h2 id="signal-values-heading">Values</h2>
          <ul className="signal-rows" aria-label={`Latest values of ${series.name}`}>
            {values.slice(0, limit).map((point) => (
              <li key={point.id}>
                <p>
                  {valueLine(point.value, series.unit)}{' '}
                  <span className="muted">
                    {formatWhen(point.at)}
                    {point.imported ? ' · from a file' : ''}
                  </span>
                </p>
                <button type="button" className="linklike muted" disabled={busy} onClick={() => removeValue(point)}>
                  Remove<span className="visually-hidden"> the value of {formatWhen(point.at)}</span>
                </button>
              </li>
            ))}
          </ul>
          {values.length > limit && (
            <button type="button" className="quiet small" onClick={() => setLimit(limit + 30)}>
              Show earlier values
            </button>
          )}
        </section>
      )}
      <details className="signal-more signal-about">
        <summary>Name, unit and more</summary>
        <p className="muted">
          {originLine(series)} · {spanLine(series)}
        </p>
        <form
          className="stack"
          aria-label="Name and unit"
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            void change({ name, unit })
          }}
        >
          <div className="signal-pair">
            <label>
              Name
              <input type="text" value={name} maxLength={80} required onChange={(event) => setName(event.target.value)} />
            </label>
            <label>
              Unit
              <input type="text" value={unit} maxLength={24} onChange={(event) => setUnit(event.target.value)} />
            </label>
          </div>
          <button type="submit" className="small" disabled={busy || !name.trim() || (name === series.name && unit === series.unit)}>
            Save
          </button>
        </form>
        <div className="signal-ways">
          {series.visible && (
            <button type="button" className="quiet small" disabled={busy} onClick={() => change({ visible: false })}>
              Hide from your cards
            </button>
          )}
          <button type="button" className="quiet small danger" disabled={busy} onClick={() => setRemoving(true)}>
            Delete this measure
          </button>
        </div>
      </details>
      {removing && (
        <Dialog
          title={`Delete ${series.name}?`}
          onCancel={() => setRemoving(false)}
          actions={
            <>
              <button type="button" className="danger" onClick={removeAll} disabled={busy}>
                Delete
              </button>
              <button type="button" className="quiet" data-first onClick={() => setRemoving(false)} disabled={busy}>
                Keep it
              </button>
            </>
          }
        >
          <p>Every value of it goes too, and cannot be brought back.</p>
        </Dialog>
      )}
    </>
  )
}
