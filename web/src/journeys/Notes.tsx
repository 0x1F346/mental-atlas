import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Journey, type JourneyEntry } from '../api/client'
import { day, PHASE_LABELS, said } from './labels'

interface Props {
  journey: Journey
  heading: string
  // Whether a note can be written now, and what to call the box.
  prompt?: string
  // Whether an entry can be marked to bring to therapy.
  flags?: boolean
  onChange: () => void
}

/**
 * What the owner wrote or recorded around a journey. Each is a source of its own and
 * goes through the pipeline like a journal entry.
 */
export default function Notes({ journey, heading, prompt, flags = false, onChange }: Props) {
  const [text, setText] = useState('')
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
      setError(said(failure, 'That did not save.'))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function keep(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    const saved = await run(async () =>
      unwrap(await api.POST('/api/v1/journeys/{journey_id}/entries', { params: { path: { journey_id: journey.id } }, body: { text } })),
    )
    if (saved) setText('')
  }

  async function flag(entry: JourneyEntry) {
    await run(async () =>
      unwrap(
        await api.PATCH('/api/v1/journeys/{journey_id}/entries/{entry_id}', {
          params: { path: { journey_id: journey.id, entry_id: entry.id } },
          body: { for_therapy: !entry.for_therapy },
        }),
      ),
    )
  }

  const entries = journey.entries ?? []
  return (
    <section aria-labelledby="journey-notes-heading" className="therapy-section">
      <h2 id="journey-notes-heading">{heading}</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {entries.length > 0 && (
        <ul className="therapy-list" aria-label={heading}>
          {entries.map((entry) => (
            <li key={entry.id} className="therapy-item">
              <p className="med-what">
                <Link to={`/sources/${entry.source_id}`}>{entry.source_kind === 'voice_note' ? 'A voice note' : 'A note'}</Link>
                <span className="muted">
                  {' '}
                  · {PHASE_LABELS[entry.phase] ?? entry.phase} · {day(entry.created_at)}
                </span>
              </p>
              {flags && (
                <label className="journey-flag">
                  <input type="checkbox" checked={entry.for_therapy} disabled={busy} onChange={() => flag(entry)} />
                  Bring this to therapy
                </label>
              )}
            </li>
          ))}
        </ul>
      )}
      {prompt && (
        <form className="stack" onSubmit={keep} aria-label={prompt}>
          <label>
            {prompt}
            <textarea rows={4} value={text} maxLength={20000} onChange={(event) => setText(event.target.value)} />
          </label>
          <p className="muted">A note is read into your atlas like a journal entry, under your review setting for notes.</p>
          <div className="row">
            <button type="submit" disabled={busy || !text.trim()}>
              Keep this note
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
