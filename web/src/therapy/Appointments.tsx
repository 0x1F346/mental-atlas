import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Appointment, type Source } from '../api/client'
import { formatDate } from '../sources/labels'
import { formatWhen, fromLocalInput, toLocalInput } from './labels'

interface Props {
  appointments: Appointment[]
  /** The owner's therapy sessions, to attach one to an appointment. */
  sessions: Source[]
  onChange: () => void
}

/** When the owner sees their therapist: what is coming up, and what has been. */
export default function Appointments({ appointments, sessions, onChange }: Props) {
  const [at, setAt] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Read once, when the list arrives: whether an appointment is still ahead.
  const [now] = useState(() => Date.now())
  const ahead = appointments.filter((row) => new Date(row.at).getTime() >= now).reverse()
  const earlier = appointments.filter((row) => new Date(row.at).getTime() < now)
  const taken = new Set(appointments.map((row) => row.source_id).filter(Boolean))
  const free = sessions.filter((source) => !taken.has(source.id))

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
    if (!when) return
    const saved = await run(async () => unwrap(await api.POST('/api/v1/therapy/appointments', { body: { at: when, notes_for_session: '' } })))
    if (saved) setAt('')
  }

  const row = (appointment: Appointment) => (
    <AppointmentRow key={appointment.id} appointment={appointment} free={free} busy={busy} run={run} />
  )

  return (
    <section aria-labelledby="appointments-heading" className="therapy-section">
      <h2 id="appointments-heading">Appointments</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {ahead.length === 0 && <p className="muted">Nothing is coming up.</p>}
      <ul className="therapy-list" aria-label="Coming up">
        {ahead.map(row)}
      </ul>
      <form className="therapy-add row" onSubmit={add}>
        <label>
          Add an appointment
          <input type="datetime-local" value={at} onChange={(event) => setAt(event.target.value)} required />
        </label>
        <button type="submit" disabled={busy || !at}>
          Add
        </button>
      </form>
      {earlier.length > 0 && (
        <details className="therapy-earlier">
          <summary>Earlier appointments ({earlier.length})</summary>
          <ul className="therapy-list" aria-label="Earlier appointments">
            {earlier.map(row)}
          </ul>
        </details>
      )}
    </section>
  )
}

interface RowProps {
  appointment: Appointment
  free: Source[]
  busy: boolean
  run: (action: () => Promise<unknown>) => Promise<boolean>
}

function AppointmentRow({ appointment, free, busy, run }: RowProps) {
  const [editing, setEditing] = useState(false)
  const [at, setAt] = useState(toLocalInput(appointment.at))
  const [notes, setNotes] = useState(appointment.notes_for_session)
  const path = { appointment_id: appointment.id }

  const patch = (body: { at?: string; notes_for_session?: string; source_id?: string | null }) =>
    run(async () => unwrap(await api.PATCH('/api/v1/therapy/appointments/{appointment_id}', { params: { path }, body })))

  async function save(event: FormEvent) {
    event.preventDefault()
    const when = fromLocalInput(at)
    if (!when) return
    if (await patch({ at: when, notes_for_session: notes })) setEditing(false)
  }

  async function remove() {
    if (!window.confirm('Remove this appointment? Its notes go with it.')) return
    await run(async () => {
      const result = await api.DELETE('/api/v1/therapy/appointments/{appointment_id}', { params: { path } })
      if (!result.response.ok) throw new Error('Could not remove it.')
    })
  }

  return (
    <li className="therapy-item">
      {editing ? (
        <form className="stack" onSubmit={save}>
          <label>
            When
            <input type="datetime-local" value={at} onChange={(event) => setAt(event.target.value)} required />
          </label>
          <label>
            Notes to take along
            <textarea rows={4} value={notes} onChange={(event) => setNotes(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy}>
              Save
            </button>
            <button type="button" className="quiet" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="therapy-when">{formatWhen(appointment.at)}</p>
          {appointment.notes_for_session && <p className="therapy-notes">{appointment.notes_for_session}</p>}
          {appointment.source_id ? (
            <p className="muted">
              Recording: <Link to={`/sources/${appointment.source_id}`}>{appointment.source_title}</Link>{' '}
              <button type="button" className="linklike muted" disabled={busy} onClick={() => patch({ source_id: null })}>
                Take it off
              </button>
            </p>
          ) : (
            free.length > 0 && (
              <label className="therapy-attach">
                Recording of this session
                <select
                  value=""
                  disabled={busy}
                  onChange={(event) => event.target.value && patch({ source_id: event.target.value })}
                >
                  <option value="">None</option>
                  {free.map((source) => (
                    <option key={source.id} value={source.id}>
                      {source.title} ({formatDate(source.occurred_at)})
                    </option>
                  ))}
                </select>
              </label>
            )
          )}
          <div className="row therapy-actions">
            <Link to={`/therapy/brief/${appointment.id}`}>Brief</Link>
            <button type="button" className="quiet small" onClick={() => setEditing(true)}>
              Change
            </button>
            <button type="button" className="quiet small danger" disabled={busy} onClick={remove}>
              Remove
            </button>
          </div>
        </>
      )}
    </li>
  )
}
