import { useEffect, useRef, useState } from 'react'

import { api, unwrap } from '../api/client'
import { formatTime } from '../sources/labels'
import { uploadSource } from '../sources/upload'
import { useQuiet } from '../sound/context'

type Stage = 'idle' | 'asking' | 'recording' | 'recorded' | 'sending'

/** The title its source takes; the owner can change it on the source's page. */
export const SPOKEN_TITLE = 'Spoken journal entry'
// What the browser is asked to record in, best first; without a match it picks its own.
const TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm']

function canRecord(): boolean {
  return typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
}

/**
 * Record a spoken entry in the browser (plan v2 section 9.3). The recording stays on this
 * device until the owner keeps it; then it goes through the voice note path like any
 * uploaded recording, and the journal gets an entry that points at it.
 */
export default function Recorder({ onKept }: { onKept: (entryId: string) => void }) {
  const [stage, setStage] = useState<Stage>('idle')
  useQuiet(stage === 'asking' || stage === 'recording')
  const [seconds, setSeconds] = useState(0)
  const [take, setTake] = useState<{ blob: Blob; url: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const url = useRef<string | null>(null)

  function release() {
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
    recorder.current = null
  }

  function forget() {
    if (url.current) URL.revokeObjectURL(url.current)
    url.current = null
    setTake(null)
  }

  // Leaving the page stops the microphone and drops a take that was not kept.
  useEffect(
    () => () => {
      if (recorder.current && recorder.current.state !== 'inactive') {
        recorder.current.ondataavailable = null
        recorder.current.onstop = null
        recorder.current.stop()
      }
      stream.current?.getTracks().forEach((track) => track.stop())
      if (url.current) URL.revokeObjectURL(url.current)
    },
    [],
  )

  useEffect(() => {
    if (stage !== 'recording') return
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500)
    return () => clearInterval(timer)
  }, [stage])

  async function start() {
    setError(null)
    forget()
    setSeconds(0)
    setStage('asking')
    try {
      const heard = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.current = heard
      const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type))
      const made = new MediaRecorder(heard, mimeType ? { mimeType } : undefined)
      const chunks: Blob[] = []
      made.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      made.onstop = () => {
        const blob = new Blob(chunks, { type: made.mimeType || mimeType || 'audio/webm' })
        release()
        if (blob.size === 0) {
          setError('Nothing was recorded.')
          setStage('idle')
          return
        }
        url.current = URL.createObjectURL(blob)
        setTake({ blob, url: url.current })
        setStage('recorded')
      }
      recorder.current = made
      made.start()
      setStage('recording')
    } catch {
      release()
      setError('The microphone could not be used. Check that this page is allowed to use it.')
      setStage('idle')
    }
  }

  function stop() {
    recorder.current?.stop()
  }

  async function keep() {
    if (!take) return
    setStage('sending')
    setError(null)
    try {
      const source = await uploadSource(take.blob, {
        kind: 'voice_note',
        title: SPOKEN_TITLE,
        occurredAt: new Date().toISOString(),
      })
      const entry = unwrap(
        await api.POST('/api/v1/journal', { body: { way: 'spoken', body: '', source_id: source.id } }),
      )
      forget()
      onKept(entry.id)
    } catch {
      setError('The recording could not be sent. It is still here; try again.')
      setStage('recorded')
    }
  }

  if (!canRecord()) {
    return <p className="muted journal-recorder-none">This browser cannot record. You can add a recording as a file.</p>
  }
  return (
    <section className="journal-recorder" aria-label="Speak an entry">
      {stage === 'idle' && (
        <button type="button" onClick={start}>
          Speak
        </button>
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
      {(stage === 'recorded' || stage === 'sending') && take && (
        <>
          {/* The owner's own voice, played back to them; there is nothing to caption yet. */}
          <audio controls src={take.url} aria-label="Your recording" />
          <div className="journal-actions">
            <button type="button" onClick={keep} disabled={stage === 'sending'}>
              {stage === 'sending' ? 'Sending…' : 'Keep it'}
            </button>
            <button type="button" className="quiet" onClick={start} disabled={stage === 'sending'}>
              Record again
            </button>
            <button
              type="button"
              className="quiet"
              disabled={stage === 'sending'}
              onClick={() => {
                forget()
                setStage('idle')
              }}
            >
              Discard
            </button>
          </div>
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
