import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { api, unwrap, type Journey, type PlanSections } from '../api/client'
import { phoneLink } from './labels'

/** Hours and minutes since the session began. No seconds: the screen stays still. */
export function elapsed(since: string, now: number): string {
  const minutes = Math.max(0, Math.floor((now - new Date(since).getTime()) / 60000))
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`
}

function Timer({ since }: { since: string }) {
  const [text, setText] = useState('')
  useEffect(() => {
    const tick = () => setText(elapsed(since, Date.now()))
    tick()
    const timer = setInterval(tick, 15000)
    return () => clearInterval(timer)
  }, [since])
  return (
    <p className="journey-session-timer" role="timer" aria-live="off" aria-label="Time since you began, in hours and minutes">
      {text}
    </p>
  )
}

type Recording = 'idle' | 'asking' | 'recording' | 'sending' | 'kept' | 'failed' | 'none'

/**
 * A voice note in session: record, stop, and it is kept. It is not played back, and
 * it is not transcribed or read until the session is over.
 */
function VoiceNote({ journeyId }: { journeyId: string }) {
  const can = typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
  const [stage, setStage] = useState<Recording>(can ? 'idle' : 'none')
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)

  function release() {
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
    recorder.current = null
  }

  useEffect(
    () => () => {
      if (recorder.current && recorder.current.state !== 'inactive') recorder.current.stop()
      stream.current?.getTracks().forEach((track) => track.stop())
    },
    [],
  )

  async function send(blob: Blob) {
    setStage('sending')
    try {
      const contentType = (blob.type.split(';')[0] ?? '').trim() || 'audio/webm'
      const target = unwrap(
        await api.POST('/api/v1/journeys/{journey_id}/voice-notes', {
          params: { path: { journey_id: journeyId } },
          body: { content_type: contentType },
        }),
      )
      // The signed link belongs to object storage, not to the API, so it is not in the client.
      const put = await fetch(target.url, { method: 'PUT', headers: target.headers, body: blob })
      if (!put.ok) throw new Error('upload failed')
      setStage('kept')
    } catch {
      setStage('failed')
    }
  }

  async function start() {
    setStage('asking')
    try {
      const heard = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.current = heard
      const made = new MediaRecorder(heard)
      const chunks: Blob[] = []
      made.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      made.onstop = () => {
        const blob = new Blob(chunks, { type: made.mimeType || 'audio/webm' })
        release()
        if (blob.size === 0) setStage('failed')
        else void send(blob)
      }
      recorder.current = made
      made.start()
      setStage('recording')
    } catch {
      release()
      setStage('failed')
    }
  }

  if (stage === 'none') return null
  return (
    <div className="journey-session-voice">
      {stage === 'recording' ? (
        <button type="button" className="journey-session-control" onClick={() => recorder.current?.stop()}>
          Stop recording
        </button>
      ) : (
        <button type="button" className="journey-session-control" disabled={stage === 'asking' || stage === 'sending'} onClick={start}>
          Record a voice note
        </button>
      )}
      <p role="status" className="journey-session-quiet">
        {stage === 'recording' && 'Recording.'}
        {stage === 'sending' && 'Keeping it.'}
        {stage === 'kept' && 'Kept. Nothing is done with it until afterwards.'}
        {stage === 'failed' && 'That one was not kept.'}
      </p>
    </div>
  )
}

function Reach({ name, how }: { name: string; how: string }) {
  const link = phoneLink(how)
  return (
    <li>
      {link ? (
        <a className="journey-session-control" href={link}>
          Call {name}
        </a>
      ) : (
        <span>
          {name}
          {how && `: ${how}`}
        </span>
      )}
    </li>
  )
}

/** The owner's bad-day plan, exactly as they wrote it, shown in place. */
function BadDayPlan({ plan }: { plan: PlanSections | null }) {
  const empty = !plan || [plan.what_helps, plan.what_to_avoid, plan.people, plan.professionals, plan.crisis_lines].every((part) => !part?.length)
  if (empty) return <p className="journey-session-quiet">Your bad-day plan has nothing written in it.</p>
  return (
    <div className="journey-session-plan">
      {(plan.what_helps ?? []).length > 0 && (
        <>
          <h3>What helps</h3>
          <ul>
            {(plan.what_helps ?? []).map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </>
      )}
      {(plan.what_to_avoid ?? []).length > 0 && (
        <>
          <h3>What to avoid</h3>
          <ul>
            {(plan.what_to_avoid ?? []).map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </>
      )}
      {(
        [
          ['People', plan.people],
          ['Professionals', plan.professionals],
          ['Crisis lines', plan.crisis_lines],
        ] as const
      ).map(
        ([title, contacts]) =>
          (contacts ?? []).length > 0 && (
            <div key={title}>
              <h3>{title}</h3>
              <ul className="journey-session-reach">
                {(contacts ?? []).map((contact, index) => (
                  <Reach key={index} name={contact.name} how={contact.how_to_reach ?? ''} />
                ))}
              </ul>
            </div>
          ),
      )}
    </div>
  )
}

/**
 * In session (plan v2 section 9.8): one dark, still screen with large controls. The
 * grounding notes, the playlist link, a timer, a one-tap call to the sitter and the
 * bad-day plan. No conversation, no questions, no prompts to capture anything.
 */
export default function SessionScreen() {
  const { journeyId = '' } = useParams()
  const navigate = useNavigate()
  const [journey, setJourney] = useState<Journey | null>(null)
  const [plan, setPlan] = useState<PlanSections | null>(null)
  const [showPlan, setShowPlan] = useState(false)
  const [ending, setEnding] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journeyId } } })
      .then((result) => {
        if (cancelled) return
        const found = unwrap(result)
        if (found.stage === 'in_session') setJourney(found)
        else navigate(`/journeys/${found.id}`, { replace: true })
      })
      .catch(() => !cancelled && setFailed(true))
    // Read now, so it is here later even if the connection is not.
    api
      .GET('/api/v1/safety-plan')
      .then((result) => !cancelled && setPlan(unwrap(result).sections))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [journeyId, navigate])

  async function end() {
    if (!journey) return
    if (!ending) {
      setEnding(true)
      return
    }
    try {
      unwrap(await api.PATCH('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journey.id } }, body: { stage: 'integrating' } }))
      navigate(`/journeys/${journey.id}`, { replace: true })
    } catch {
      setFailed(true)
      setEnding(false)
    }
  }

  const call = journey ? phoneLink(journey.sitter_contact) : null
  return (
    <main className="journey-session">
      {failed && <p role="alert">That did not work. Nothing was lost.</p>}
      {journey && (
        <>
          <h1 className="visually-hidden">{journey.title}: in session</h1>
          <Timer since={journey.started_at ?? new Date().toISOString()} />
          {journey.grounding_notes && (
            <section aria-label="Your grounding notes" className="journey-session-notes">
              {journey.grounding_notes}
            </section>
          )}
          <div className="journey-session-controls">
            {journey.sitter_name &&
              (call ? (
                <a className="journey-session-control" href={call}>
                  Call {journey.sitter_name}
                </a>
              ) : (
                <p className="journey-session-quiet">
                  {journey.sitter_name}
                  {journey.sitter_contact && `: ${journey.sitter_contact}`}
                </p>
              ))}
            {journey.playlist_url && (
              <a className="journey-session-control" href={journey.playlist_url} target="_blank" rel="noreferrer">
                Open the playlist
              </a>
            )}
            <button type="button" className="journey-session-control" aria-expanded={showPlan} onClick={() => setShowPlan((shown) => !shown)}>
              Bad-day plan
            </button>
            {showPlan && <BadDayPlan plan={plan} />}
            <VoiceNote journeyId={journey.id} />
          </div>
          <div className="journey-session-end">
            <button type="button" className="journey-session-control journey-session-last" onClick={end}>
              {ending ? 'Tap again to end the session' : 'End the session'}
            </button>
            {ending && (
              <button type="button" className="journey-session-control" onClick={() => setEnding(false)}>
                Not yet
              </button>
            )}
          </div>
        </>
      )}
    </main>
  )
}
