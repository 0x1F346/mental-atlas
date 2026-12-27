import { type FormEvent, useState } from 'react'

import { api, type Source, unwrap } from '../api/client'

/** The local calendar day of a timestamp, as a date input wants it. */
export function dayOf(iso: string): string {
  const date = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

interface Props {
  source: Source
  onDone: () => void
}

/** Change a source's title or the day it happened. */
export default function SourceEdit({ source, onDone }: Props) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState(source.title)
  const [date, setDate] = useState(dayOf(source.occurred_at))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [redated, setRedated] = useState(false)

  function start() {
    setTitle(source.title)
    setDate(dayOf(source.occurred_at))
    setError(null)
    setOpen(true)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    const dateChanged = date !== dayOf(source.occurred_at)
    const titleChanged = title.trim() !== source.title
    if (!dateChanged && !titleChanged) {
      setOpen(false)
      return
    }
    setBusy(true)
    setError(null)
    try {
      unwrap(
        await api.PATCH('/api/v1/sources/{source_id}', {
          params: { path: { source_id: source.id } },
          body: {
            title: titleChanged ? title.trim() : null,
            // Noon local time, as at upload, so the day survives any time zone.
            occurred_at: dateChanged ? new Date(`${date}T12:00:00`).toISOString() : null,
          },
        }),
      )
      setRedated(dateChanged && source.status === 'ready')
      setOpen(false)
      onDone()
    } catch {
      setError('That could not be saved. Try again.')
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <div className="source-edit">
        <button type="button" className="linklike muted" onClick={start}>
          Edit title or date
        </button>
        {redated && (
          <p className="muted" role="status">
            The date is changed, and first and last seen in your atlas follow in a moment. Dates worked
            out from the old one, such as "last week", stay as they were until you extract again.
          </p>
        )}
      </div>
    )
  }
  return (
    <form className="source-edit card stack" onSubmit={save} aria-label="Edit this source">
      <label>
        Title
        <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
      </label>
      <label>
        Date it happened
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button type="submit" disabled={busy}>
          Save
        </button>
        <button type="button" className="linklike" onClick={() => setOpen(false)} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  )
}
