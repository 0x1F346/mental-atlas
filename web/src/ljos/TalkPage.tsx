import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { api, ApiFailure, unwrap, type Conversation, type Greeting, type Turn } from '../api/client'
import CheckInForm from '../checkin/CheckInForm'
import { MEDICATION } from '../features'
import { Icon } from '../icons'
import DoseOffers from '../medication/DoseOffers'
import PlanContacts from '../plan/PlanContacts'
import type { Subject } from './ask'
import GreetingLine from './GreetingLine'
import Ljos from './Ljos'
import { readEvents } from './stream'

const REVIEW_POLL_MS = 10_000
const FAILED = 'That did not go through. What you wrote is still in the box.'
// The message was taken and the reply did not arrive: the box is empty by then, and
// writing the same words again would make a second turn. Draft wording.
const NO_REPLY = 'Your message was kept, but the reply did not reach this page. Open the conversation again in a moment.'
// Why his model gave no reply, under the fixed line he says instead. Draft wording.
const WHY: Record<string, string> = {
  model_output_truncated: 'His answer was cut off before it was finished.',
  model_output_invalid: 'His answer came back in a form that could not be read.',
  model_timeout: 'The model took too long to answer.',
  model_unavailable: 'The model could not be reached, or was busy.',
  model_auth_failed: 'The model did not accept your API key.',
  model_rejected_request: 'The model did not accept the request.',
  model_refused: 'The model declined to answer this.',
}
type Stance = NonNullable<Conversation['stance']>
// How Ljós meets the owner in one conversation. He is a mirror unless they pick another.
const STANCES: { key: Stance; label: string; says: string }[] = [
  { key: 'mirror', label: 'Mirror', says: 'Reflects what you say and what your atlas holds.' },
  { key: 'coach', label: 'Coach', says: 'Helps you get clear on a next step that is yours to choose.' },
  { key: 'challenger', label: 'Challenger', says: 'Tests what you say against what your atlas holds.' },
]
const DERIVED_NAMES = { pattern: 'Pattern', tension: 'Tension', blind_spot: 'Blind spot' } as const
// When a cited check-in was made, in the owner's own time.
const checkInTime = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })

interface TalkProps {
  /** In the window that opens from Ljós in the corner, over whatever page is open (D-131). */
  embedded?: boolean
  /** Put that window away. */
  onClose?: () => void
  /** What the owner is asking about, from its card in the atlas. It goes with every
   * message until it is taken off (D-149). */
  subject?: Subject | null
  onSubjectOff?: () => void
}

/** A conversation with Ljós on a page of its own (plan v2 section 10). */
export default function TalkPage() {
  return <Talk />
}

/**
 * A conversation with Ljós. On its page, `/talk` picks up the open conversation or waits
 * for a first message and `/talk/:id` shows one conversation. In the corner window it
 * does the same and keeps which conversation is open to itself, so the page under it
 * stays where it is.
 */
export function Talk({ embedded = false, onClose, subject = null, onSubjectOff }: TalkProps) {
  const params = useParams()
  const navigate = useNavigate()
  const [held, setHeld] = useState<string | null>(null)
  const conversationId = embedded ? (held ?? undefined) : params.conversationId
  /** Show this conversation, or none: by address on the page, in place in the window. */
  const open = useCallback(
    (id: string | null) => {
      if (embedded) setHeld(id)
      else navigate(id ? `/talk/${id}` : '/talk', { replace: true })
    },
    [embedded, navigate],
  )
  const [conversation, setConversation] = useState<Conversation | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [stance, setStance] = useState<Stance>('mirror')
  // Ljós's reply while it is being written. Replaced by the stored turn at the end.
  const [writing, setWriting] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  // The check-in control, opened in place; and whether one was just saved.
  const [checkingIn, setCheckingIn] = useState(false)
  const [checkedIn, setCheckedIn] = useState(false)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Why his latest reply is the fixed line, when it is.
  const [why, setWhy] = useState<{ turnId: string; says: string } | null>(null)
  // "Not now" for a part of life, just said by the button or in the owner's own words.
  const [notNow, setNotNow] = useState<string | null>(null)
  // The owner's latest message, read for a dose they said they took or skipped.
  const [told, setTold] = useState<{ id: string; text: string } | null>(null)
  // The return greeting, shown before the owner has written anything.
  const [greeting, setGreeting] = useState<Greeting | null>(null)
  // `?opening=catch_up` or `pick_up`: the owner's answer to the choice after a long gap.
  const opening = useSearchParams()[0].get('opening')
  const chosen = embedded ? null : opening
  const loaded = useRef<string | null>(null)
  const end = useRef<HTMLDivElement | null>(null)
  const box = useRef<HTMLTextAreaElement | null>(null)
  const ended = conversation?.ended_at != null

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        if (conversationId) {
          if (loaded.current === conversationId) return
          const found = unwrap(
            await api.GET('/api/v1/conversations/{conversation_id}', {
              params: { path: { conversation_id: conversationId } },
            }),
          )
          if (cancelled) return
          loaded.current = found.id
          setConversation(found)
          setTurns(found.turns)
        } else {
          const all = unwrap(await api.GET('/api/v1/conversations'))
          if (cancelled) return
          const going = all.find((row) => row.ended_at === null)
          if (going) {
            open(going.id)
            return
          }
          // Someone who has not met Ljós is met by him: he speaks first, once.
          // If that cannot be read, the page still works as a plain conversation.
          const companion = await api
            .GET('/api/v1/companion')
            .then((result) => unwrap(result))
            .catch(() => null)
          if (cancelled) return
          const stage = companion?.onboarding_stage
          if (companion?.greeting && (chosen === 'catch_up' || chosen === 'pick_up')) {
            // He opens the conversation the way the owner chose.
            const begun = unwrap(
              await api.POST('/api/v1/conversations', { body: { opened_from: 'talk', opening: chosen } }),
            )
            if (cancelled) return
            loaded.current = begun.id
            setConversation(begun)
            setTurns(begun.turns)
            open(begun.id)
            setError(null)
            return
          }
          setGreeting(companion?.greeting ?? null)
          if (stage === 'new') {
            const meeting = unwrap(
              await api.POST('/api/v1/conversations', { body: { opening: 'first_meeting' } }),
            )
            if (cancelled) return
            loaded.current = meeting.id
            setConversation(meeting)
            setTurns(meeting.turns)
            open(meeting.id)
            setError(null)
            return
          }
          loaded.current = null
          setConversation(null)
          setTurns([])
        }
        setError(null)
      } catch (failure) {
        if (cancelled) return
        if (failure instanceof ApiFailure && failure.code === 'conversation_not_found') {
          open(null)
          return
        }
        setError('Could not load the conversation.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [conversationId, open, chosen])

  // Asked about something new: a conversation that has ended makes room for the next one,
  // and the box is ready to write in.
  const [askedAbout, setAskedAbout] = useState(subject)
  if (askedAbout !== subject) {
    setAskedAbout(subject)
    if (subject && ended) setHeld(null)
  }
  useEffect(() => {
    if (subject) box.current?.focus()
  }, [subject])

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [turns, writing])

  // What he heard goes through the pipeline after a pause or at the end. Look now and
  // then for whether it is waiting in the review window.
  const id = conversation?.id
  const waiting = conversation?.review_waiting ?? false
  const onMap = conversation?.on_map ?? false
  const hasTurns = turns.some((turn) => turn.role === 'owner')
  useEffect(() => {
    if (!id || waiting || onMap || !hasTurns) return
    const timer = window.setInterval(async () => {
      try {
        const found = unwrap(
          await api.GET('/api/v1/conversations/{conversation_id}', {
            params: { path: { conversation_id: id } },
          }),
        )
        if (found.review_waiting || found.on_map) {
          setConversation((before) =>
            before && before.id === found.id
              ? { ...before, review_waiting: found.review_waiting, on_map: found.on_map, source_id: found.source_id }
              : before,
          )
        }
      } catch {
        // A missed look is tried again at the next one.
      }
    }, REVIEW_POLL_MS)
    return () => window.clearInterval(timer)
  }, [id, waiting, onMap, hasTurns])

  // After a reply that never arrived the page shows what the server holds: the
  // owner's turn is there even if its event was lost with the stream.
  const reread = useCallback(async (id: string) => {
    try {
      const stored = unwrap(
        await api.GET('/api/v1/conversations/{conversation_id}', { params: { path: { conversation_id: id } } }),
      )
      setTurns(stored.turns)
    } catch {
      // The page keeps what it has.
    }
  }, [])

  const send = useCallback(
    async (text: string) => {
      setBusy(true)
      setError(null)
      // The conversation the message was stored in, once the server has taken it.
      let kept: string | null = null
      let answered = false
      let failure: string | undefined
      try {
        let current = conversation
        if (!current) {
          // A greeting that asked something becomes his first turn, so the reply knows it.
          current = unwrap(
            await api.POST('/api/v1/conversations', { body: { opened_from: 'talk', opening: 'greeting', ...(stance === 'mirror' ? {} : { stance }) },
            }),
          )
          loaded.current = current.id
          setConversation(current)
          setTurns(current.turns)
          open(current.id)
        }
        const result = await api.POST('/api/v1/conversations/{conversation_id}/turns', {
          params: { path: { conversation_id: current.id } },
          body: { text, ...(subject ? { about: { kind: subject.kind, id: subject.id } } : {}) },
          parseAs: 'stream',
        })
        if (!result.response.ok || !result.data) {
          setError(FAILED)
          return
        }
        setDraft('')
        kept = current.id
        for await (const event of readEvents(result.data as ReadableStream<Uint8Array>)) {
          if (event.type === 'owner_turn' && event.turn) {
            const said = event.turn
            setTurns((before) => [...before, said])
            setTold({ id: said.id, text: said.text })
            setWriting('')
          } else if (event.type === 'delta') {
            setWriting((before) => (before ?? '') + (event.text ?? ''))
          } else if (event.type === 'failed') {
            // What was written so far is not kept; the stored turn that follows is.
            setWriting('')
            failure = event.code ?? undefined
            // He gave way to something the owner said after this: that turn's reply answers both.
            if (event.code === 'superseded') answered = true
          } else if (event.type === 'ljos_turn' && event.turn) {
            const said = event.turn
            const state = event.state
            const declined = event.not_now
            answered = true
            const says = failure && WHY[failure]
            if (says) setWhy({ turnId: said.id, says })
            // He took the owner's words as "not now": the question says so, and so does the page.
            setTurns((before) => [
              ...before.map((turn) =>
                declined && turn.asked?.name === declined ? { ...turn, asked: { ...turn.asked, declined: true } } : turn,
              ),
              said,
            ])
            if (declined) setNotNow(declined)
            setWriting(null)
            // A hard turn moves him to quiet; the page follows what the server decided.
            if (state) setConversation((before) => before && { ...before, state })
          }
        }
        // A stream that ends without his turn is a reply that never came.
        if (!answered) setError(NO_REPLY)
      } catch {
        setError(kept ? NO_REPLY : FAILED)
      } finally {
        setWriting(null)
        setBusy(false)
        if (kept && !answered) void reread(kept)
      }
    },
    [conversation, open, reread, stance, subject],
  )

  function submit(event: FormEvent) {
    event.preventDefault()
    const text = draft.trim()
    if (text && !busy) void send(text)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      const text = draft.trim()
      if (text && !busy) void send(text)
    }
  }

  async function endConversation() {
    if (!conversation) return
    try {
      const ended = unwrap(
        await api.POST('/api/v1/conversations/{conversation_id}/end', {
          params: { path: { conversation_id: conversation.id } },
        }),
      )
      setConversation(ended)
      // The end of the first meeting adds his last line.
      setTurns(ended.turns)
    } catch {
      setError('Could not end the conversation.')
    }
  }

  // The button under a question from his queue: not now, for that part of life.
  async function declineTopic(lifeArea: string, name: string) {
    setError(null)
    try {
      unwrap(
        await api.PUT('/api/v1/topics', {
          body: { scope: 'life_area', target: lifeArea, preference: 'not_now', origin: 'conversation' },
        }),
      )
      setTurns((before) =>
        before.map((turn) =>
          turn.asked?.life_area === lifeArea ? { ...turn, asked: { ...turn.asked, declined: true } } : turn,
        ),
      )
      setNotNow(name)
    } catch {
      setError('Could not save that. Nothing was changed.')
    }
  }

  /** The owner picks how Ljós meets them in this conversation (M29-T1). */
  async function pickStance(next: Stance) {
    setStance(next)
    if (!conversation) return
    try {
      // This conversation and no other: starting one could end the one on screen.
      const current = unwrap(
        await api.PUT('/api/v1/conversations/{conversation_id}/stance', {
          params: { path: { conversation_id: conversation.id } },
          body: { stance: next },
        }),
      )
      setConversation((before) => before && { ...before, stance: current.stance })
    } catch {
      setStance(conversation.stance ?? 'mirror')
      setError('Could not change that. Nothing was changed.')
    }
  }

  // The page is the document's main part. The window lies over another page, which has its own.
  const Frame = embedded ? 'section' : 'main'
  const inputId = embedded ? 'talk-window-input' : 'talk-input'
  const shownStance: Stance = conversation?.stance ?? stance
  // In the first meeting the way to the review window is under his own words.
  const handedOver = turns.some((turn) => turn.handover)
  return (
    <Frame className={embedded ? 'talk talk-window' : 'talk'}>
      <header className="talk-head">
        <Ljos state={conversation?.state ?? 'listening'} size={embedded ? 46 : 64} />
        {embedded ? <h2>Ljós</h2> : <h1>Ljós</h1>}
        <Link to="/atlas/noted" className="talk-noted">
          What Ljós noted
        </Link>
        {!ended && (
          <button
            type="button"
            className="quiet small"
            aria-expanded={checkingIn}
            // Not while the page is still loading: the greeting and the turns arrive
            // above the form and would move it under the owner's finger.
            disabled={loading}
            onClick={() => {
              setCheckedIn(false)
              setCheckingIn((open) => !open)
            }}
          >
            Check in
          </button>
        )}
        {conversation && !ended && hasTurns && (
          <button type="button" className="quiet small" onClick={endConversation} disabled={busy}>
            End conversation
          </button>
        )}
        {embedded && (
          <>
            <Link
              to={conversation ? `/talk/${conversation.id}` : '/talk'}
              className="icon-button talk-window-tool"
              aria-label="Open the conversation on its own page"
              title="Open on its own page"
              onClick={onClose}
            >
              <Icon name="expand" size={16} />
            </Link>
            <button
              type="button"
              className="icon-button talk-window-tool"
              aria-label="Put the conversation away"
              title="Put away (Esc)"
              onClick={onClose}
            >
              <Icon name="minus" size={18} />
            </button>
          </>
        )}
      </header>

      {!ended && !loading && !conversation?.first_meeting && (
        <div className="talk-stance">
          <label className="inline">
            <span>Ljós as</span>
            <select value={shownStance} onChange={(event) => void pickStance(event.target.value as Stance)}>
              {STANCES.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <span className="muted">{STANCES.find((item) => item.key === shownStance)?.says}</span>
        </div>
      )}

      {!conversation && !loading && greeting && <GreetingLine greeting={greeting} />}

      <ol className="talk-turns" aria-label="Conversation" aria-busy={loading}>
        {turns.map((turn) => (
          <li key={turn.id} className={`turn turn-${turn.role}`}>
            <span className="turn-who">{turn.role === 'owner' ? 'You' : 'Ljós'}</span>
            <p>{turn.text}</p>
            {why?.turnId === turn.id && <span className="muted turn-why">{why.says}</span>}
            {turn.cited && turn.cited.length > 0 && (
              <ul className="turn-cited" aria-label="What this rests on">
                {turn.cited.map((item) => (
                  <li key={`${item.kind}-${item.id}`}>
                    {item.kind === 'derived' && item.derived_type ? (
                      // Worked out by analysis, never said: the chip always says what it is.
                      <Link to="/atlas/patterns" className="cited-chip">
                        {DERIVED_NAMES[item.derived_type]}: {item.label}
                        <span className="cited-guess">
                          {item.status === 'observed' ? ' (an observation)' : ' (a guess)'}
                        </span>
                      </Link>
                    ) : item.kind === 'constellation' ? (
                      // How the map is gathered, said by nobody: the chip says so, and opens it there.
                      <Link to={`/atlas?constellation=${item.id}`} className="cited-chip">
                        Constellation: {item.label}
                        <span className="cited-guess"> (a grouping, not something said)</span>
                      </Link>
                    ) : item.node_id ? (
                      <Link to={`/atlas?node=${item.node_id}`} className="cited-chip">
                        {item.label}
                        {item.status === 'hypothesis' && <span className="cited-guess"> (a guess)</span>}
                      </Link>
                    ) : (
                      <span className="cited-chip">
                        {item.label}
                        {item.at && `, ${checkInTime.format(new Date(item.at))}`}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {turn.asked && !turn.asked.declined && (
              <button
                type="button"
                className="quiet small turn-not-now"
                onClick={() => {
                  if (turn.asked) void declineTopic(turn.asked.life_area, turn.asked.name)
                }}
              >
                Not now
              </button>
            )}
            {(turn.script === 'crisis' || turn.script === 'crisis_followup') && <PlanContacts />}
            {turn.offers_plan && turn.script !== 'crisis' && turn.script !== 'crisis_followup' && (
              <Link to="/plan" className="turn-plan">
                Open your bad-day plan
              </Link>
            )}
            {turn.handover &&
              (conversation?.review_waiting && conversation.source_id ? (
                <Link to={`/review/${conversation.source_id}?then=atlas`} className="turn-plan">
                  Look over what Ljós heard
                </Link>
              ) : conversation?.on_map ? (
                <Link to="/atlas" className="turn-plan">
                  Open your map
                </Link>
              ) : (
                <span className="turn-wait">It will be ready in a moment.</span>
              ))}
          </li>
        ))}
        {writing !== null && (
          <li className="turn turn-ljos turn-writing" aria-live="polite">
            <span className="turn-who">Ljós</span>
            <p>{writing || '…'}</p>
          </li>
        )}
      </ol>
      <div ref={end} />

      {conversation?.review_waiting && conversation.source_id && writing === null && !handedOver && (
        <p className="talk-review">
          I have put what I heard into notes for you to check.{' '}
          <Link to={`/review/${conversation.source_id}`}>See what Ljós heard</Link>
        </p>
      )}

      {checkingIn && !ended && (
        <section className="talk-checkin" aria-label="How are you today?">
          <h2>How are you today?</h2>
          <CheckInForm
            onSaved={() => {
              setCheckingIn(false)
              setCheckedIn(true)
              // A low check-in turns him quiet; the server decides, the page follows.
              if (conversation) {
                void api
                  .GET('/api/v1/conversations/{conversation_id}', {
                    params: { path: { conversation_id: conversation.id } },
                  })
                  .then((result) => {
                    const state = unwrap(result).state
                    setConversation((before) => before && { ...before, state })
                  })
                  .catch(() => {
                    // The next reply carries his state as well.
                  })
              }
            }}
          />
        </section>
      )}
      {checkedIn && (
        <p className="talk-checked-in" role="status">
          Checked in.
        </p>
      )}

      {MEDICATION && told && <DoseOffers key={told.id} said={told.text} />}

      {notNow && (
        <p className="talk-checked-in" role="status">
          Noted: not now for {notNow}. Ljós will not bring it up himself. You can change this in{' '}
          <Link to="/settings">Settings</Link>.
        </p>
      )}

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {ended ? (
        <p className="talk-ended">
          This conversation has ended.{' '}
          {embedded ? (
            <button type="button" className="linklike" onClick={() => open(null)}>
              Start a new one
            </button>
          ) : (
            <Link to="/talk">Start a new one</Link>
          )}
        </p>
      ) : (
        <form className="talk-form" onSubmit={submit}>
          {subject && (
            <p className="talk-subject">
              <span className="muted">About</span> {subject.name}
              {subject.sure && <span className="cited-guess">({subject.sure})</span>}
              <button
                type="button"
                className="icon-button"
                aria-label={`Stop asking about ${subject.name}`}
                title="Talk about something else"
                onClick={onSubjectOff}
              >
                <Icon name="close" size={14} />
              </button>
            </p>
          )}
          <label htmlFor={inputId} className="visually-hidden">
            Write to Ljós
          </label>
          <textarea
            ref={box}
            id={inputId}
            autoFocus={embedded}
            rows={2}
            value={draft}
            placeholder={subject ? 'What would you like to ask?' : 'Write to Ljós'}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <button type="submit" disabled={busy || !draft.trim()}>
            Send
          </button>
        </form>
      )}
    </Frame>
  )
}
