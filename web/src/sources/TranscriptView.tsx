import { useDeferredValue, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import type { Drawn, Source, Transcript } from '../api/client'
import { TYPE_LABELS, typeColour } from '../map/appearance'
import Pager from '../shell/Pager'
import { formatTime } from './labels'
import SessionPlayer, { type PlayerHandle, type TimelineTurn } from './SessionPlayer'
import { pieceAt, pieces } from './spans'
import { useOpenAt } from './useOpenAt'

type Segment = Transcript['segments'][number]
export interface Voice {
  role: 'self' | 'therapist' | 'other'
  name: string
}

/** Lines to a part: a few minutes of talk, a screen or two to read. */
export const PER_PART = 25

function count(value: number, noun: string): string {
  return `${value} ${noun}${value === 1 ? '' : 's'}`
}

/** What a part covers: its minutes in the recording, or else its lines. */
function partLabel(segments: readonly Segment[], part: number): string {
  const lines = segments.slice(part * PER_PART, (part + 1) * PER_PART)
  const from = lines[0]?.start_ms
  const to = lines.findLast((line) => line.end_ms != null)?.end_ms
  if (from != null && to != null) return `${formatTime(from)} to ${formatTime(to)}`
  return `Lines ${part * PER_PART + 1} to ${part * PER_PART + lines.length}`
}

interface Props {
  source: Source
  transcript: Transcript
  drawn: Drawn | null
  voiceName: (speakerId: string) => Voice
  /** The line a link asked for, and the quote in it. */
  target: string
  quote: string | null
  /** Changes with each new visit to the page. */
  visit: string
}

/**
 * What was said, a part at a time (D-171). A part is gone to by its minutes, by the
 * timeline of the recording, or by looking for a word.
 */
export default function TranscriptView({ source, transcript, drawn, voiceName, target, quote, visit }: Props) {
  const { segments } = transcript
  const player = useRef<PlayerHandle>(null)
  const top = useRef<HTMLDivElement>(null)
  const partOf = (id: string) => Math.max(0, Math.floor(segments.findIndex((line) => line.id === id) / PER_PART))
  const targetId = target.replace(/^segment-/, '')

  // Another link into the same transcript goes to its own part.
  const [open, setOpen] = useState({ target, part: partOf(targetId) })
  if (open.target !== target) setOpen({ target, part: partOf(targetId) })
  const [words, setWords] = useState('')
  const sought = useDeferredValue(words.trim().toLocaleLowerCase())
  const [foundPage, setFoundPage] = useState(0)
  // The line being heard. The part turns with it while the owner stays on the part that plays.
  const [heard, setHeard] = useState<string | null>(null)

  const found = useMemo(
    () => (sought ? segments.filter((line) => line.text.toLocaleLowerCase().includes(sought)) : null),
    [segments, sought],
  )
  const drawnBySegment = useMemo(() => new Map((drawn?.segments ?? []).map((line) => [line.segment_id, line])), [drawn])
  const list = found ?? segments
  const pages = Math.max(1, Math.ceil(list.length / PER_PART))
  const page = Math.min(found ? foundPage : open.part, pages - 1)
  const shown = list.slice(page * PER_PART, (page + 1) * PER_PART)
  useOpenAt(target ? ['opened-quote', target] : [], true, visit)

  const turns: TimelineTurn[] = useMemo(
    () =>
      segments.flatMap((line) =>
        line.start_ms != null && line.end_ms != null
          ? [{ id: line.id, start_ms: line.start_ms, end_ms: line.end_ms, role: voiceName(line.speaker_id).role }]
          : [],
      ),
    [segments, voiceName],
  )
  const durationMs = source.duration_ms ?? turns.reduce((most, turn) => Math.max(most, turn.end_ms), 0)
  const canPlay = Boolean(source.audio_media_id) && turns.length > 0 && durationMs > 0
  const drawnCount = drawn ? drawn.statements + drawn.concepts + drawn.relationships : 0

  function turnTo(next: number) {
    if (found) setFoundPage(next)
    else setOpen({ target, part: next })
    top.current?.scrollIntoView?.({ block: 'start' })
  }

  /** Out of what was found, to where it stands in the conversation. */
  function showInPlace(id: string) {
    setWords('')
    setOpen({ target, part: partOf(id) })
    requestAnimationFrame(() => document.getElementById(`segment-${id}`)?.scrollIntoView?.({ block: 'center' }))
  }

  function hear(ms: number, chosen: boolean) {
    const line = turns.findLast((turn) => turn.start_ms <= ms)
    if (!line || (line.id === heard && !chosen)) return
    const follows = chosen || (heard !== null && partOf(heard) === open.part)
    setHeard(line.id)
    if (follows && partOf(line.id) !== open.part) setOpen({ target, part: partOf(line.id) })
  }

  const pager = <Pager page={page} pages={pages} of={found ? 'lines found' : 'the transcript'} onPage={turnTo} />
  return (
    <section aria-label="Transcript" className="transcript-section">
      <h2 className="visually-hidden">Transcript</h2>
      {canPlay && source.audio_media_id && (
        <SessionPlayer ref={player} mediaId={source.audio_media_id} durationMs={durationMs} turns={turns} onTime={hear} />
      )}
      {(transcript.removed_turns ?? 0) > 0 && (
        <p className="muted transcript-note" data-testid="removed-turns">
          {transcript.removed_turns === 1
            ? '1 short acknowledgement was left out, and the speech around it joined.'
            : `${transcript.removed_turns} short acknowledgements were left out, and the speech around them joined.`}
        </p>
      )}
      {drawn && drawnCount > 0 && (
        <p className="drawn-counts" data-testid="drawn-counts">
          <strong>{count(drawnCount, 'item')} drawn into the atlas</strong>
          {`: ${count(drawn.statements, 'statement')}, ${count(drawn.concepts, 'concept')}, ${count(drawn.relationships, 'relationship')}. `}
          <span className="muted">
            <mark className="quote-span">Marked words</mark> became statements.
          </span>
        </p>
      )}
      <div ref={top} className="transcript-top" />
      {segments.length > PER_PART && (
        <div className="transcript-tools">
          <input
            type="search"
            value={words}
            onChange={(event) => {
              setWords(event.target.value)
              setFoundPage(0)
            }}
            placeholder="Find in this transcript"
            aria-label="Find in this transcript"
          />
          {found ? (
            <span role="status">{found.length === 0 ? 'No line says that' : `${count(found.length, 'line')} found`}</span>
          ) : (
            <label className="inline">
              Go to
              <select value={page} onChange={(event) => turnTo(Number(event.target.value))}>
                {Array.from({ length: pages }, (_, part) => (
                  <option key={part} value={part}>
                    {partLabel(segments, part)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {pager}
        </div>
      )}
      <ol className={`transcript${segments.some((line) => line.start_ms != null) ? ' timed' : ''}`}>
        {shown.map((segment) => {
          const voice = voiceName(segment.speaker_id)
          const isTarget = target === `segment-${segment.id}`
          const line = drawnBySegment.get(segment.id)
          const startMs = segment.start_ms
          const parts = pieces(segment.text, line?.quotes ?? [])
          const asked = isTarget ? line?.quotes.find((one) => one.statement_id === quote) : undefined
          const askedPart = asked ? pieceAt(parts, asked.start) : -1
          return (
            <li
              key={segment.id}
              id={`segment-${segment.id}`}
              className={`segment by-${voice.role}${isTarget ? ' target' : ''}${heard === segment.id ? ' heard' : ''}`}
            >
              {startMs != null &&
                (canPlay ? (
                  <button
                    type="button"
                    className="segment-time"
                    aria-label={`Play from ${formatTime(startMs)}`}
                    onClick={() => player.current?.playFrom(startMs)}
                  >
                    {formatTime(startMs)}
                  </button>
                ) : (
                  <span className="segment-time">{formatTime(startMs)}</span>
                ))}
              <div>
                <span className={`who speaker speaker-${voice.role}`}>
                  {voice.name}
                  {isTarget && <span className="opened">Opened from the atlas</span>}
                </span>
                <p>
                  {parts.map((piece, index) =>
                    piece.quoted ? (
                      <mark
                        key={index}
                        id={index === askedPart ? 'opened-quote' : undefined}
                        className={index === askedPart ? 'quote-span asked' : 'quote-span'}
                      >
                        {piece.text}
                      </mark>
                    ) : (
                      piece.text
                    ),
                  )}
                </p>
                {found && (
                  <button type="button" className="linklike" onClick={() => showInPlace(segment.id)}>
                    Show in the conversation
                  </button>
                )}
                {line && line.concepts.length > 0 && (
                  <div className="segment-concepts" role="group" aria-label="Concepts from this line">
                    {line.concepts.map((concept) => (
                      <Link
                        key={concept.id}
                        to={`/atlas?node=${concept.id}`}
                        className={concept.is_hypothesis ? 'line-chip hypothesis' : 'line-chip'}
                        title={`${TYPE_LABELS[concept.type]}. ${concept.status_line}`}
                      >
                        <span className="line-chip-dot" style={{ background: typeColour(concept.type) }} />
                        {concept.name}
                        {concept.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </li>
          )
        })}
      </ol>
      {pages > 1 && <div className="transcript-foot">{pager}</div>}
    </section>
  )
}
