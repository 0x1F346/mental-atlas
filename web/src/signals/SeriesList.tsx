import { useState, type FormEvent } from 'react'

import { api, unwrap, type SignalSeries } from '../api/client'
import { originLine, spanLine } from './labels'

interface Props {
  series: SignalSeries[]
  onChange: () => void
}

/**
 * The owner's series: switch one on to chart it, make one to enter by hand, or remove
 * one with all its values.
 */
export default function SeriesList({ series, onChange }: Props) {
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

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
    if (!name.trim()) return
    const saved = await run(async () => unwrap(await api.POST('/api/v1/signals', { body: { name, unit } })))
    if (saved) {
      setName('')
      setUnit('')
    }
  }

  async function show(row: SignalSeries, visible: boolean) {
    await run(async () =>
      unwrap(await api.PATCH('/api/v1/signals/{key}', { params: { path: { key: row.key } }, body: { visible } })),
    )
  }

  async function remove(row: SignalSeries) {
    if (!window.confirm(`Remove ${row.name} and every value of it?`)) return
    await run(async () => {
      const answer = await api.DELETE('/api/v1/signals/{key}', { params: { path: { key: row.key } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
    })
  }

  return (
    <section aria-labelledby="signal-series-heading" className="therapy-section">
      <h2 id="signal-series-heading">Your series</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {series.length === 0 && <p className="muted">Nothing yet. Add a series to enter by hand, or bring a file in.</p>}
      <ul className="therapy-list" aria-label="Your series">
        {series.map((row) => (
          <li key={row.key} className="therapy-item">
            <p className="med-what">
              <span className="med-name">{row.name}</span> {row.unit && <span className="med-dose">{row.unit}</span>}
            </p>
            <p className="muted">
              {originLine(row)} · {spanLine(row)}
            </p>
            <div className="row therapy-actions">
              <label className="signal-switch">
                <input type="checkbox" checked={row.visible} disabled={busy} onChange={(event) => show(row, event.target.checked)} />
                Chart<span className="visually-hidden"> {row.name}</span>
              </label>
              <button type="button" className="quiet small danger" disabled={busy} onClick={() => remove(row)}>
                Remove<span className="visually-hidden"> {row.name}</span>
              </button>
            </div>
          </li>
        ))}
      </ul>
      <details className="therapy-earlier" open={series.length === 0 || undefined}>
        <summary>Add a series</summary>
        <form className="stack med-add" onSubmit={add} aria-label="Add a series">
          <label>
            What it measures
            <input type="text" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} required />
          </label>
          <label>
            Unit (optional)
            <input type="text" value={unit} maxLength={24} onChange={(event) => setUnit(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !name.trim()}>
              Add this series
            </button>
          </div>
        </form>
      </details>
    </section>
  )
}
