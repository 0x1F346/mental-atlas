import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type BlindSpot, type Pattern, type PatternDetail, type Tension } from '../api/client'
import { Icon, typeIcon, type IconName } from '../icons'
import TakeWith from '../ljos/TakeWith'
import { TYPE_LABELS } from '../map/appearance'
import StatusLine from '../map/StatusLine'
import type { EvidenceItem } from '../map/types'
import { formatDate } from '../sources/labels'
import { transcriptLink } from '../sources/transcriptLink'

const SPEAKERS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const

/** Opens a concept's quotes, or those of one of its relationships. Without it, cards link to the map. */
export type OpenQuotes = (nodeId: string, edgeId?: string | null) => void

interface Concept {
  id: string
  name: string
  type: keyof typeof TYPE_LABELS
}

/** How sure a finding is, said beside it when Ljós is asked about it. */
const sureOf = (status: string) => (status === 'observed' ? 'an observation' : 'a guess')

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

function ToQuotes({
  nodeId,
  edgeId,
  onOpen,
  className,
  children,
}: {
  nodeId: string
  edgeId?: string | null
  onOpen?: OpenQuotes
  className?: string
  children: ReactNode
}) {
  if (onOpen) {
    return (
      <button type="button" className={className ?? 'linklike'} onClick={() => onOpen(nodeId, edgeId)}>
        {children}
      </button>
    )
  }
  return (
    <Link className={className} to={`/atlas?node=${nodeId}${edgeId ? `&edge=${edgeId}` : ''}`}>
      {children}
    </Link>
  )
}

function ConceptChip({ concept, onOpen }: { concept: Concept; onOpen?: OpenQuotes }) {
  return (
    <ToQuotes nodeId={concept.id} onOpen={onOpen} className="chip concept-chip">
      <span aria-hidden="true">
        <Icon name={typeIcon(concept.type)} size={14} />
      </span>
      <span className="visually-hidden">{TYPE_LABELS[concept.type]}: </span>
      {concept.name}
    </ToQuotes>
  )
}

function Kind({ icon, children }: { icon: IconName; children: ReactNode }) {
  return (
    <p className="kind">
      <Icon name={icon} size={15} />
      {children}
    </p>
  )
}

/** One quote with who said it, when and where, and the way to its place in the transcript. */
export function Quote({ item }: { item: EvidenceItem }) {
  return (
    <li className={`quote stance-${item.stance}`}>
      <p className="quote-meta">
        <span className={`speaker speaker-${item.speaker_role}`}>{SPEAKERS[item.speaker_role]}</span>
        <span>{formatDate(item.said_at)}</span>
        <span className="quote-source">
          <Icon name={item.audio_media_id ? 'waveform' : 'page'} size={14} />
          {item.source_title}
        </span>
      </p>
      <blockquote>“{item.quote}”</blockquote>
      <div className="quote-actions">
        <Link to={transcriptLink(item.source_id, item.segment_id, item.statement_id)} className="to-transcript">
          Open in transcript
          <Icon name="arrow" size={15} />
        </Link>
      </div>
    </li>
  )
}

interface PatternProps {
  pattern: Pattern
  /** Already loaded, as the map's panel has it; otherwise fetched when the card is opened. */
  detail?: PatternDetail
  startOpen?: boolean
  onOpen?: OpenQuotes
}

/** A pattern: its steps in order, and on request the events it was seen in with their quotes. */
export function PatternCard({ pattern, detail: given, startOpen = false, onOpen }: PatternProps) {
  const [open, setOpen] = useState(startOpen)
  const [detail, setDetail] = useState<PatternDetail | null>(given ?? null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!open || detail) return
    let cancelled = false
    api
      .GET('/api/v1/patterns/{pattern_id}', { params: { path: { pattern_id: pattern.id } } })
      .then((result) => !cancelled && setDetail(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [open, detail, pattern.id])

  return (
    <article className="derived-card pattern-card" aria-label={`Pattern: ${pattern.name}`}>
      <Kind icon="pattern">Pattern</Kind>
      <h3 className="visually-hidden">{pattern.name}</h3>
      <ol className="pattern-steps" aria-label="Steps, in order">
        {pattern.steps.map((step, index) => (
          <li key={`${step.id}:${index}`}>
            {index > 0 && (
              <span className="then" aria-hidden="true">
                <Icon name="arrow" size={14} />
              </span>
            )}
            <ConceptChip concept={step} onOpen={onOpen} />
          </li>
        ))}
      </ol>
      <StatusLine status={pattern.status} line={pattern.status_line} hypothesis={pattern.is_hypothesis} />
      <p className="muted">
        Seen in {count(pattern.event_count, 'event', 'events')}, from{' '}
        {count(pattern.source_count, 'source', 'sources')}.
      </p>
      <button type="button" className="quiet small" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? 'Hide the events and quotes' : 'Show the events and quotes'}
      </button>
      <p>
        <Link to={`/experiments?from=${pattern.id}`} className="quiet small">
          Try an experiment about this
        </Link>
      </p>
      {open && failed && (
        <p role="alert" className="error">
          Could not load the events.
        </p>
      )}
      {open && detail && (
        <ul className="pattern-events">
          {detail.events.map(({ event, quotes }) => (
            <li key={event.id}>
              <h4>
                <ToQuotes nodeId={event.id} onOpen={onOpen}>
                  {event.name}
                </ToQuotes>
              </h4>
              <ul className="quotes" aria-label={`Quotes behind ${event.name}`}>
                {quotes.map((item) => (
                  <Quote key={item.id} item={item} />
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      <TakeWith kind="derived" id={pattern.id} name={pattern.name} sure={sureOf(pattern.status)} />
    </article>
  )
}

/** A tension: two things that pull against each other, or one thing said both ways. */
export function TensionCard({ tension, onOpen }: { tension: Tension; onOpen?: OpenQuotes }) {
  const first = tension.sides[0]
  return (
    <article className="derived-card tension-card" aria-label={`Tension: ${tension.name}`}>
      <Kind icon="tension">Tension</Kind>
      <h3>{tension.name}</h3>
      <StatusLine status={tension.status} line={tension.status_line} hypothesis={tension.is_hypothesis} />
      <p className="muted">
        {tension.sides.length > 1 ? 'These two seem to pull against each other.' : 'This has been said both ways.'}
      </p>
      <p className="derived-sides">
        {tension.sides.map((side) => (
          <ConceptChip key={side.id} concept={side} onOpen={onOpen} />
        ))}
      </p>
      {first && (
        <ToQuotes nodeId={first.id} edgeId={tension.edge_id} onOpen={onOpen} className="to-quotes">
          See the quotes
          <Icon name="arrow" size={15} />
        </ToQuotes>
      )}
      <TakeWith kind="derived" id={tension.id} name={tension.name} sure={sureOf(tension.status)} />
    </article>
  )
}

/** A blind spot: something that has come up more than once and the owner has not said. */
export function BlindSpotCard({ spot, onOpen }: { spot: BlindSpot; onOpen?: OpenQuotes }) {
  return (
    <article className="derived-card blind-spot-card" aria-label={`Blind spot: ${spot.name}`}>
      <Kind icon="blind_spot">Blind spot · {TYPE_LABELS[spot.concept.type]}</Kind>
      <h3>{spot.name}</h3>
      <StatusLine status={spot.status} line={spot.status_line} hypothesis={spot.is_hypothesis} />
      <p className="muted">It has come up in {count(spot.source_count, 'source', 'sources')}.</p>
      <ToQuotes nodeId={spot.concept.id} onOpen={onOpen} className="to-quotes">
        See the quotes
        <Icon name="arrow" size={15} />
      </ToQuotes>
      <TakeWith kind="derived" id={spot.id} name={spot.name} sure={sureOf(spot.status)} />
    </article>
  )
}
