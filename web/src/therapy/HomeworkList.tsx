import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Homework } from '../api/client'
import { formatDay, ORIGIN_LABELS } from './labels'

interface Props {
  homework: Homework[]
  onChange: () => void
}

type Change = { text?: string; due_on?: string | null; state?: 'open' | 'done' | 'dropped' }

/** What the owner means to do between sessions. A date is shown as a date; nothing here says "late". */
export default function HomeworkList({ homework, onChange }: Props) {
  const [text, setText] = useState('')
  const [dueOn, setDueOn] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const proposed = homework.filter((item) => item.state === 'proposed')
  const open = homework.filter((item) => item.state === 'open')
  const closed = homework.filter((item) => item.state === 'done' || item.state === 'dropped')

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
    if (!text.trim()) return
    const saved = await run(async () =>
      unwrap(await api.POST('/api/v1/homework', { body: { text, due_on: dueOn || null } })),
    )
    if (saved) {
      setText('')
      setDueOn('')
    }
  }

  const row = (item: Homework) => <HomeworkRow key={item.id} item={item} busy={busy} run={run} />

  return (
    <section aria-labelledby="homework-heading" className="therapy-section">
      <h2 id="homework-heading">Homework</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {proposed.length > 0 && (
        <>
          <h3 className="therapy-sub">Suggested from your sessions</h3>
          <p className="muted">Nothing here is on your list until you take it.</p>
          <ul className="therapy-list" aria-label="Suggested homework">
            {proposed.map(row)}
          </ul>
        </>
      )}
      {open.length === 0 && <p className="muted">Nothing on the list.</p>}
      <ul className="therapy-list" aria-label="Homework to do">
        {open.map(row)}
      </ul>
      <form className="therapy-add stack" onSubmit={add}>
        <label>
          Add something to do
          <input type="text" value={text} maxLength={500} onChange={(event) => setText(event.target.value)} />
        </label>
        <div className="row">
          <label>
            By (optional)
            <input type="date" value={dueOn} onChange={(event) => setDueOn(event.target.value)} />
          </label>
          <button type="submit" disabled={busy || !text.trim()}>
            Add
          </button>
        </div>
      </form>
      {closed.length > 0 && (
        <details className="therapy-earlier">
          <summary>Done or dropped ({closed.length})</summary>
          <ul className="therapy-list" aria-label="Done or dropped">
            {closed.map(row)}
          </ul>
        </details>
      )}
    </section>
  )
}

interface RowProps {
  item: Homework
  busy: boolean
  run: (action: () => Promise<unknown>) => Promise<boolean>
}

function HomeworkRow({ item, busy, run }: RowProps) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(item.text)
  const [dueOn, setDueOn] = useState(item.due_on ?? '')
  const path = { homework_id: item.id }

  const patch = (body: Change) =>
    run(async () => unwrap(await api.PATCH('/api/v1/homework/{homework_id}', { params: { path }, body })))

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    if (await patch({ text, due_on: dueOn || null })) setEditing(false)
  }

  if (editing) {
    return (
      <li className="therapy-item">
        <form className="stack" onSubmit={save}>
          <label>
            What it is
            <input type="text" value={text} maxLength={500} onChange={(event) => setText(event.target.value)} />
          </label>
          <label>
            By (optional)
            <input type="date" value={dueOn} onChange={(event) => setDueOn(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !text.trim()}>
              Save
            </button>
            <button type="button" className="quiet" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      </li>
    )
  }

  const said = [
    item.state === 'done' ? 'Done' : '',
    item.state === 'dropped' ? 'Dropped' : '',
    (item.state === 'open' || item.state === 'proposed') && item.due_on ? `By ${formatDay(item.due_on)}` : '',
    ORIGIN_LABELS[item.origin],
  ].filter(Boolean)
  return (
    <li className={`therapy-item homework-${item.state}`}>
      <p className="homework-text">{item.text}</p>
      {said.length > 0 && <p className="muted homework-meta">{said.join(' · ')}</p>}
      {item.from_quote && (
        <blockquote className="homework-quote">
          <span className={`who speaker speaker-${item.origin === 'therapist' ? 'therapist' : 'self'}`}>
            {item.origin === 'therapist' ? 'Therapist' : 'Me'}
          </span>
          <q>{item.from_quote}</q>
        </blockquote>
      )}
      {item.from_source_id && item.from_source_title && (
        <p className="muted homework-from">
          From{' '}
          <Link to={`/sources/${item.from_source_id}${item.from_segment_id ? `#segment-${item.from_segment_id}` : ''}`}>
            {item.from_source_title}
          </Link>
        </p>
      )}
      <div className="row therapy-actions">
        {item.state === 'proposed' && (
          <>
            <button type="button" className="small" disabled={busy} onClick={() => patch({ state: 'open' })}>
              Take it
            </button>
            <button type="button" className="quiet small" disabled={busy} onClick={() => patch({ state: 'dropped' })}>
              Not for me
            </button>
          </>
        )}
        {item.state === 'open' && (
          <>
            <button type="button" className="small" disabled={busy} onClick={() => patch({ state: 'done' })}>
              Done
            </button>
            <button type="button" className="quiet small" disabled={busy} onClick={() => patch({ state: 'dropped' })}>
              Drop
            </button>
          </>
        )}
        {(item.state === 'done' || item.state === 'dropped') && (
          <button type="button" className="quiet small" disabled={busy} onClick={() => patch({ state: 'open' })}>
            Take up again
          </button>
        )}
        <button type="button" className="quiet small" onClick={() => setEditing(true)}>
          Change
        </button>
      </div>
    </li>
  )
}
