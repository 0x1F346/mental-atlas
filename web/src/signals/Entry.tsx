import { useEffect, useState, type FormEvent } from 'react'

import { api, unwrap, type SignalPoint, type SignalSeries } from '../api/client'
import { formatWhen, fromLocalInput } from '../therapy/labels'
import { localNow, valueLine } from './labels'

interface Props {
  series: SignalSeries[]
  // Changes when anything on the page was saved, so the latest values are read again.
  version: number
  onChange: () => void
}

const LATEST = 8

/**
 * One value, entered by hand, for any series: one the owner made or one a file brought
 * in. A value for a moment that already has one replaces it.
 */
export default function Entry({ series, version, onChange }: Props) {
  const [chosen, setChosen] = useState('')
  const [at, setAt] = useState(localNow)
  const [value, setValue] = useState('')
  const [latest, setLatest] = useState<SignalPoint[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const key = series.some((row) => row.key === chosen) ? chosen : (series[0]?.key ?? '')
  const current = series.find((row) => row.key === key)

  useEffect(() => {
    if (!key) return
    let cancelled = false
    api
      .GET('/api/v1/signals/{key}', { params: { path: { key }, query: { limit: LATEST } } })
      .then((result) => !cancelled && setLatest(unwrap(result).values))
      .catch(() => !cancelled && setLatest([]))
    return () => {
      cancelled = true
    }
  }, [key, version])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      onChange()
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    const when = fromLocalInput(at)
    const number = Number(value.replace(',', '.'))
    if (!key || !when || value.trim() === '' || !Number.isFinite(number)) {
      setError('Give a time and a number.')
      return
    }
    const saved = await run(async () =>
      unwrap(await api.POST('/api/v1/signals/{key}/points', { params: { path: { key } }, body: { at: when, value: number } })),
    )
    if (saved) setValue('')
  }

  async function remove(point: SignalPoint) {
    await run(async () => {
      const answer = await api.DELETE('/api/v1/signals/{key}/points/{point_id}', {
        params: { path: { key, point_id: point.id } },
      })
      if (!answer.response.ok) throw new Error('Could not remove it.')
    })
  }

  if (series.length === 0) return null
  return (
    <section aria-labelledby="signal-entry-heading" className="therapy-section">
      <h2 id="signal-entry-heading">Enter a value</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <form className="stack med-add" onSubmit={add} aria-label="Enter a value">
        <label>
          Series
          <select value={key} onChange={(event) => setChosen(event.target.value)}>
            {series.map((row) => (
              <option key={row.key} value={row.key}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          When
          <input type="datetime-local" value={at} onChange={(event) => setAt(event.target.value)} required />
        </label>
        <label>
          Value{current?.unit ? ` (${current.unit})` : ''}
          <input type="text" inputMode="decimal" value={value} onChange={(event) => setValue(event.target.value)} required />
        </label>
        <div className="row">
          <button type="submit" disabled={busy || value.trim() === ''}>
            Save this value
          </button>
        </div>
      </form>
      {current && latest.length > 0 && (
        <ul className="therapy-list signal-latest" aria-label={`Latest values of ${current.name}`}>
          {[...latest].reverse().map((point) => (
            <li key={point.id} className="therapy-item signal-value">
              <span>
                <span className="med-name">{valueLine(point.value, current.unit)}</span>{' '}
                <span className="muted">
                  {formatWhen(point.at)}
                  {point.imported ? ' · from a file' : ''}
                </span>
              </span>
              <button type="button" className="quiet small danger" disabled={busy} onClick={() => remove(point)}>
                Remove<span className="visually-hidden"> the value of {formatWhen(point.at)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
