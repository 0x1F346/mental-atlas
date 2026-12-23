import { useEffect, useState } from 'react'

import { api, unwrap, type CheckIn, type Practice, type PracticeSession } from '../api/client'
import CheckInForm from '../checkin/CheckInForm'
import { aboutLine, steps } from './labels'

interface Props {
  practice: Practice
  onClose: () => void
}

/** Minutes and seconds, as a clock shows them. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds))
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`
}

function now(): number {
  return Date.now()
}

/** The time since a session began, counted by the device. It only counts: nothing rings. */
function Timer({ since, minutes }: { since: number; minutes: number | null | undefined }) {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    const tick = () => setElapsed((now() - since) / 1000)
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [since])
  return (
    <p className="practice-timer" role="timer" aria-live="off" aria-label="Time so far">
      <span className="practice-clock">{clock(elapsed)}</span>
      {minutes ? <span className="muted"> of about {minutes === 1 ? 'a minute' : `${minutes} minutes`}</span> : null}
    </p>
  )
}

/**
 * One session of a practice (plan v2 section 9.7): a check-in before if wanted, the
 * words and a timer, then a check-in and a note after if wanted. Everything but
 * beginning and ending is optional, and nothing is counted.
 */
export default function Player({ practice, onClose }: Props) {
  const [session, setSession] = useState<PracticeSession | null>(null)
  const [startedAt, setStartedAt] = useState(0)
  const [before, setBefore] = useState<CheckIn | null>(null)
  const [after, setAfter] = useState<CheckIn | null>(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const ended = Boolean(session?.ended_at)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
      return false
    } finally {
      setBusy(false)
    }
  }

  function begin() {
    return run(async () => {
      const made = unwrap(
        await api.POST('/api/v1/practice-sessions', {
          body: { practice_id: practice.id, before_check_in_id: before?.id ?? null },
        }),
      )
      setStartedAt(now())
      setSession(made)
    })
  }

  function change(body: { end?: boolean; after_check_in_id?: string | null; note?: string | null }) {
    if (!session) return Promise.resolve(false)
    return run(async () => {
      const saved = unwrap(
        await api.PATCH('/api/v1/practice-sessions/{session_id}', {
          params: { path: { session_id: session.id } },
          body: { ...body, end: body.end ?? false },
        }),
      )
      setSession(saved)
    })
  }

  async function finish() {
    const text = note.trim()
    if (text || after) {
      const saved = await change({ after_check_in_id: after?.id ?? null, note: text || null })
      if (!saved) return
    }
    onClose()
  }

  return (
    <section aria-labelledby="practice-player-heading" className="practice-player">
      <h2 id="practice-player-heading">{practice.title}</h2>
      <p className="muted">{aboutLine(practice)}</p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {!session && (
        <>
          <details className="therapy-earlier">
            <summary>Check in first (optional)</summary>
            {before ? <p className="muted">Checked in.</p> : <CheckInForm onSaved={setBefore} />}
          </details>
          <div className="row">
            <button type="button" disabled={busy} onClick={begin}>
              Begin
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={onClose}>
              Not now
            </button>
          </div>
        </>
      )}

      {session && !ended && (
        <>
          <Timer since={startedAt} minutes={practice.minutes} />
          {practice.url && (
            <p>
              <a href={practice.url} target="_blank" rel="noreferrer">
                Open the link
              </a>
            </p>
          )}
          <ol className="practice-steps" aria-label="The practice">
            {steps(practice.script).map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
          <div className="row">
            <button type="button" disabled={busy} onClick={() => change({ end: true })}>
              I’m done
            </button>
          </div>
        </>
      )}

      {session && ended && (
        <>
          <details className="therapy-earlier">
            <summary>Check in now (optional)</summary>
            {after ? <p className="muted">Checked in.</p> : <CheckInForm onSaved={setAfter} />}
          </details>
          <label>
            A few words about it (optional)
            <textarea rows={4} value={note} maxLength={4000} onChange={(event) => setNote(event.target.value)} />
            <span className="muted">A note is read like a journal entry, and what it says can reach your atlas.</span>
          </label>
          <div className="row">
            <button type="button" disabled={busy} onClick={finish}>
              {note.trim() ? 'Save and close' : 'Close'}
            </button>
          </div>
        </>
      )}
    </section>
  )
}
