import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { inApp } from '../native/app'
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
  /** Send the take on its way. Returns the address of what it became. */
  send: (take: Take, name: string) => Promise<string>
}

/**
 * Record, hear it back, and keep it or let it go (plan v2 section 9.3, D-151). The
 * recording stays on this device until the owner keeps it, and letting it go is asked twice.
 */
export default function RecordingControls({ recording, label, startLabel, notYet, suggestedName, send }: Props) {
  const id = useId()
  const navigate = useNavigate()
  const { stage, seconds, take, error, start, stop, keep, forget } = recording
  const [name, setName] = useState<string | null>(null)
  // What the owner asked for that would lose the take, until they say they are sure.
  const [losing, setLosing] = useState<'again' | 'discard' | null>(null)
  const chosen = (name ?? suggestedName ?? '').trim()
  const sending = stage === 'sending'
  // Sending goes on when the owner looks at something else, and does not call them back.
  const here = useRef(false)
  useEffect(() => {
    here.current = true
    return () => {
      here.current = false
    }
  }, [])

  function sendIt() {
    void keep(async (kept) => {
      const address = await send(kept, chosen)
      if (here.current) navigate(address)
    })
  }

  function lose() {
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
          <p className="journal-recording">
            <span className="journal-recording-dot" aria-hidden="true" />
            {/* The time is not part of the news: a screen reader would say it every second. */}
            <span role="status">Recording</span>{' '}
            <span className="journal-recording-time">{formatTime(seconds * 1000)}</span>
          </p>
          <button type="button" onClick={stop}>
            Stop
          </button>
          {inApp && (
            <p className="journal-hint">
              The screen stays on while it records. If you lock the phone or go to another app, it ends
              there and keeps what it has.
            </p>
          )}
        </>
      )}
      {take && (stage === 'recorded' || sending) && (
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
                disabled={sending}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
          )}
          {losing ? (
            <div
              role="alertdialog"
              aria-labelledby={`${id}-sure`}
              className="journal-actions"
              onKeyDown={(event) => event.key === 'Escape' && setLosing(null)}
            >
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
              <button type="button" onClick={sendIt} disabled={sending || (suggestedName !== undefined && !chosen)}>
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
          <p className="journal-hint">
            {sending
              ? `You can look at other pages while it is sent. Keep ${inApp ? 'the app' : 'this tab'} open.`
              : 'Nothing has left this device yet. “Keep it” sends it to be transcribed and read.'}
          </p>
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
