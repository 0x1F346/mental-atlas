import { useState, type FormEvent } from 'react'

import { api, unwrap, type SignalSeries } from '../api/client'
import Dialog from '../shell/Dialog'
import { fromLocalInput } from '../therapy/labels'
import { localNow } from './labels'
import { useSaving } from './useSaving'

const NEW = 'new'

interface Props {
  series: SignalSeries[]
  /** The measure it is opened on, from that measure's own page. */
  of?: string
  onSaved: () => void
  onClose: () => void
}

/**
 * One value, entered by hand, for any measure: one of the owner's own, one a file brought
 * in, or a new one that is made with it. A value for a moment that has one replaces it.
 */
export default function AddValue({ series, of, onSaved, onClose }: Props) {
  const [key, setKey] = useState(of ?? series.find((row) => row.visible)?.key ?? series[0]?.key ?? NEW)
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('')
  const [at, setAt] = useState(localNow)
  const [value, setValue] = useState('')
  const { busy, error, setError, run } = useSaving()
  const making = key === NEW
  const current = series.find((row) => row.key === key)

  async function save(event: FormEvent) {
    event.preventDefault()
    const when = fromLocalInput(at)
    const number = Number(value.replace(',', '.'))
    if (!when || value.trim() === '' || !Number.isFinite(number)) {
      setError('Give a time and a number.')
      return
    }
    const saved = await run(async () => {
      let target = key
      if (making) {
        target = unwrap(await api.POST('/api/v1/signals', { body: { name, unit } })).key
        // Made now, whatever becomes of the value: a second press must not make it again.
        setKey(target)
        onSaved()
      }
      unwrap(await api.POST('/api/v1/signals/{key}/points', { params: { path: { key: target } }, body: { at: when, value: number } }))
    })
    if (!saved) return
    onSaved()
    onClose()
  }

  return (
    <Dialog title="Add a value" onCancel={onClose}>
      <form className="stack" onSubmit={save} aria-label="Add a value">
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {series.length > 0 && (
          <label>
            Measure
            <select value={key} onChange={(event) => setKey(event.target.value)}>
              {series.map((row) => (
                <option key={row.key} value={row.key}>
                  {row.name}
                </option>
              ))}
              <option value={NEW}>Something new…</option>
            </select>
          </label>
        )}
        {making && (
          <div className="signal-pair">
            <label>
              What you measure
              <input type="text" value={name} maxLength={80} placeholder="Sleep" onChange={(event) => setName(event.target.value)} required />
            </label>
            <label>
              Unit (optional)
              <input type="text" value={unit} maxLength={24} placeholder="hours" onChange={(event) => setUnit(event.target.value)} />
            </label>
          </div>
        )}
        <label>
          Value{current?.unit ? ` (${current.unit})` : ''}
          <input
            data-first
            type="text"
            inputMode="decimal"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            required
          />
        </label>
        <label>
          When
          <input type="datetime-local" value={at} onChange={(event) => setAt(event.target.value)} required />
        </label>
        <button type="submit" disabled={busy || value.trim() === '' || (making && !name.trim())}>
          Save
        </button>
      </form>
    </Dialog>
  )
}
