import { useId, useState } from 'react'

import { formatTime } from '../sources/labels'
import { canRecord, type Recording, type Take } from './useRecording'

interface Props {
  recording: Recording
  /** What this part of the page is called. */
  label: string
  startLabel: string
  /** Why it cannot start yet, if it cannot. */
  notYet?: string | null
  /** With one, the take can be named before it is kept. */
  suggestedName?: string
  /** Send the take on its way. When it fails, the take is still here. */
  onKeep: (take: Take, name: string) => Promise<void>
}

/**
 * Record, hear it back, and keep it or let it go (plan v2 section 9.3, D-151). The
 * recording stays on this device until the owner keeps it, and letting it go is asked twice.
 */
export default function RecordingControls({ recording, label, startLabel, notYet, suggestedName, onKeep }: Props) {
  const id = useId()
  const { stage, seconds, take, start, stop, forget } = recording
  const [name, setName] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [failed, setFailed] = useState(false)
  // What the owner asked for that would lose the take, until they say they are sure.
  const [losing, setLosing] = useState<'again' | 'discard' | null>(null)
  const chosen = (name ?? suggestedName ?? '').trim()
  const error = failed ? 'The recording could not be sent. It is still here; try again.' : recording.error

  async function keep() {
    if (!take) return
    setSending(true)
    setFailed(false)
    try {
      await onKeep(take, chosen)
      setName(null)
      forget()
    } catch {
      setFailed(true)
    } finally {
      setSending(false)
    }
  }

  function lose() {
    setFailed(false)
    setLosing(null)
    if (losing === 'again') void start()
    else forget()
  }

  if (!canRecord()) {
    return <p className="muted journal-recorder-none">This browser cannot record. You can add a recording as a file.</p>
  }
  return (
    <section className="journal-recorder" aria-label={label}>
      {stage === 'idle' && (
        <>
          <button type="button" disabled={Boolean(notYet)} onClick={start}>
            {startLabel}
          </button>
          {notYet && <p className="journal-hint">{notYet}</p>}
        </>
      )}
      {stage === 'asking' && <p role="status">Waiting for the microphone…</p>}
      {stage === 'recording' && (
        <>
          <p role="status" className="journal-recording">
            <span className="journal-recording-dot" aria-hidden="true" />
            Recording <span className="journal-recording-time">{formatTime(seconds * 1000)}</span>
          </p>
          <button type="button" onClick={stop}>
            Stop
          </button>
        </>
      )}
      {stage === 'recorded' && take && (
        <>
          {/* The owner's own voice, played back to them; there is nothing to caption yet. */}
          <audio controls src={take.url} aria-label="Your recording" />
          {suggestedName !== undefined && (
            <label htmlFor={`${id}-name`} className="recording-name">
              Name
              <input
                id={`${id}-name`}
                value={name ?? suggestedName}
                maxLength={200}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
          )}
          {losing ? (
            <div role="alertdialog" aria-labelledby={`${id}-sure`} className="journal-actions">
              <p id={`${id}-sure`}>Are you sure? This recording is nowhere else and cannot be brought back.</p>
              <button type="button" className="danger" onClick={lose}>
                Yes, let it go
              </button>
              <button type="button" className="quiet" autoFocus onClick={() => setLosing(null)}>
                Go back
              </button>
            </div>
          ) : (
            <div className="journal-actions">
              <button type="button" onClick={keep} disabled={sending || (suggestedName !== undefined && !chosen)}>
                {sending ? 'Sending…' : 'Keep it'}
              </button>
              <button type="button" className="quiet" onClick={() => setLosing('again')} disabled={sending}>
                Record again
              </button>
              <button type="button" className="quiet" onClick={() => setLosing('discard')} disabled={sending}>
                Discard
              </button>
            </div>
          )}
          <p className="journal-hint">Nothing has left this device yet. Keep it sends it to be transcribed and read.</p>
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  )
}
