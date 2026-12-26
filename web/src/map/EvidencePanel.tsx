import { Fragment, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap } from '../api/client'
import { LIFE_AREA_LABELS } from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import { formatDate, formatTime } from '../sources/labels'
import { NOTICED_LABELS, TYPE_LABELS } from './appearance'
import type { Lens } from './lens'
import AskLjos from '../ljos/AskLjos'
import BringToTherapy from '../therapy/BringToTherapy'
import { transcriptLink } from '../sources/transcriptLink'
import ItemControls from './ItemControls'
import { labelValue } from './labels'
import { namesToShow, relationshipOf } from './people'
import { groupRelationships } from './relationships'
import StatusLine from './StatusLine'
import { CHAPTER_NAMES, CHAPTERS, chaptersOf, leadsTo } from './chapters'
import type { Chapter, Evidence, EvidenceItem, Landmark, NodeDetail, Relationship } from './types'
import { useItemChange } from './useItemChange'
import WhenWasThis from './WhenWasThis'

const SPEAKERS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const
/** Newest first. Quotes said at the same moment keep the order the API gave them. */
function newestFirst(items: EvidenceItem[]): EvidenceItem[] {
  return [...items].sort((a, b) => Date.parse(b.said_at) - Date.parse(a.said_at))
}

interface Props {
  /** The selected concept; null when a relationship line is selected instead. */
  node: NodeDetail | null
  evidence: Evidence
  onSelectNode: (id: string) => void
  onSelectEdge: (edgeId: string) => void
  onClose: () => void
  /** Every concept on the map, for choosing where to merge. */
  landmarks: Landmark[]
  /** Called once the worker has applied an owner's change. `gone` when the item left the map. */
  onApplied: (gone: boolean) => void
  /** Relationship types switched off on the map; they are left out of Related too. */
  hiddenTypes?: ReadonlySet<string>
  /** Start choosing a second concept, to see what connects the two. */
  onCompare?: () => void
  /** The framework switched on over the map, if one is: its name for this kind of concept is shown too. */
  lens?: Lens | null
  /** The colour of the part of life a concept belongs to. */
  colourOf?: (id: string) => string | undefined
  /** The chapter the map is on. What was said about it comes first, and the rest says where it is. */
  chapter?: Chapter | null
  onSlide?: (to: Chapter) => void
  /** Called once the owner has said which chapters this concept is in. */
  onPlaced?: (chapters: Chapter[]) => void
}

/** The quotes behind a concept or a relationship, each traceable to its moment in a source. */
export default function EvidencePanel({
  node,
  evidence,
  onSelectNode,
  onSelectEdge,
  onClose,
  landmarks,
  onApplied,
  hiddenTypes,
  onCompare,
  lens,
  colourOf,
  chapter = null,
  onSlide,
  onPlaced,
}: Props) {
  const shown = node ? node.relationships.filter((item) => !hiddenTypes?.has(item.type)) : []
  const unseen = node ? node.relationships.length - shown.length : 0
  // On a chapter: what is connected here, then what each other chapter connects it to.
  const elsewhere = new Map<Chapter, Relationship[]>()
  const related = shown.filter((item) => {
    if (!node || !chapter) return true
    const chapters = chaptersOf(node, item)
    if (chapters.length === 0 || chapters.includes(chapter)) return true
    for (const one of chapters) elsewhere.set(one, [...(elsewhere.get(one) ?? []), item])
    return false
  })
  // The owner's own rune is not a subject: everything is about it.
  const ownRune = landmarks.some((mark) => mark.is_self && mark.id === evidence.target_id)
  const audio = useRef<HTMLAudioElement>(null)
  const removal = useItemChange()
  const [removing, setRemoving] = useState<string | null>(null)

  async function removeQuote(item: EvidenceItem) {
    setRemoving(item.id)
    const applied = await removal.run(() =>
      api
        .DELETE('/api/v1/{kind}/{item_id}', { params: { path: { kind: 'evidence', item_id: item.id } } })
        .then(unwrap),
    )
    setRemoving(null)
    if (applied) onApplied(false)
  }
  const stopAt = useRef<number | null>(null)
  const [playing, setPlaying] = useState<string | null>(null)
  const [audioError, setAudioError] = useState(false)

  async function play(item: EvidenceItem) {
    const element = audio.current
    if (!element || !item.audio_media_id) return
    if (playing === item.id) {
      element.pause()
      setPlaying(null)
      return
    }
    try {
      if (element.dataset.mediaId !== item.audio_media_id) {
        // Signed links are short-lived, so one is fetched at the moment of playing.
        const link = unwrap(
          await api.GET('/api/v1/media/{media_id}/link', {
            params: { path: { media_id: item.audio_media_id } },
          }),
        )
        element.src = link.url
        element.dataset.mediaId = item.audio_media_id
      }
      const start = (item.start_ms ?? 0) / 1000
      stopAt.current = item.end_ms != null ? item.end_ms / 1000 + 0.4 : null
      element.currentTime = start
      await element.play()
      setPlaying(item.id)
      setAudioError(false)
    } catch {
      setAudioError(true)
      setPlaying(null)
    }
  }

  const quotes = newestFirst(evidence.items)
  const fromHere = chapter ? quotes.filter((item) => item.chapters.includes(chapter)) : []
  const grouped: [string | null, EvidenceItem[]][] =
    chapter && fromHere.length > 0 && fromHere.length < quotes.length
      ? [
          [`About ${CHAPTER_NAMES[chapter].toLowerCase()}`, fromHere],
          ['About other times, or no time given', quotes.filter((item) => !item.chapters.includes(chapter))],
        ]
      : [[null, quotes]]
  const supports = quotes.filter((item) => item.stance === 'supports').length
  const sourceCount = new Set(quotes.map((item) => item.source_id)).size
  const oldest = quotes.at(-1)
  const newest = quotes[0]

  const relationship = node && !node.is_self ? relationshipOf(node.attributes) : null
  const otherNames = node ? namesToShow(node.aliases, relationship) : []

  return (
    <aside className="evidence-panel" aria-label="Evidence">
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind" style={{ color: node ? colourOf?.(node.id) : undefined }}>
            {node && <Icon name={typeIcon(node.type)} size={15} />}
            {node ? TYPE_LABELS[node.type] : 'Relationship'}
            {node && lens?.terms[node.type] ? ` (${lens.name}: ${lens.terms[node.type]})` : ''}
            {node?.kind ? ` · ${node.kind.replace('_', ' ')}` : ''}
            {relationship ? ` · ${relationship}` : ''}
            {node ? ` · ${LIFE_AREA_LABELS[node.life_area]}` : ''}
          </p>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
            <Icon name="close" size={20} />
          </button>
        </div>
        <h2>{evidence.title}</h2>
        {node?.labels && Object.keys(node.labels).length > 0 && (
          <ul className="label-chips" aria-label="Labels">
            {Object.entries(node.labels).map(([field, value]) => (
              <li key={field} className={`label-chip label-${value}`}>
                {labelValue(value)}
              </li>
            ))}
          </ul>
        )}
        {otherNames.length > 0 && <p className="muted">Also called {otherNames.join(', ')}</p>}
        {node?.description && <p className="description">{node.description}</p>}
        <StatusLine status={evidence.status} line={evidence.status_line} hypothesis={evidence.is_hypothesis} />
      </header>

      {node && onCompare && (
        <p className="panel-compare">
          <button type="button" className="linklike" onClick={onCompare}>
            See what connects this to…
          </button>{' '}
          <span className="muted">or shift-click another concept.</span>
        </p>
      )}

      <ItemControls
        key={`${evidence.target_kind}:${evidence.target_id}`}
        node={node}
        evidence={evidence}
        landmarks={landmarks}
        onApplied={onApplied}
      />
      <p className="panel-bring">
        {(evidence.target_kind === 'node' || evidence.target_kind === 'edge') && !ownRune && (
          <AskLjos
            kind={evidence.target_kind}
            id={evidence.target_id}
            name={evidence.title}
            sure={evidence.is_hypothesis ? 'a guess' : null}
          />
        )}
        <BringToTherapy kind={evidence.target_kind} id={evidence.target_id} name={evidence.title} />
      </p>

      {node && (
        <dl className="facts">
          <div>
            <dt>Noticed by</dt>
            <dd>
              {node.noticed_by.length > 0
                ? node.noticed_by.map((who) => NOTICED_LABELS[who]).join(', ')
                : 'Nobody yet'}
            </dd>
          </div>
          <div>
            <dt>Seen</dt>
            <dd>{node.evidence_count === 1 ? 'Once' : `${node.evidence_count} times`}</dd>
            {sourceCount > 0 && (
              <dd className="sub">{sourceCount === 1 ? 'in 1 source' : `across ${sourceCount} sources`}</dd>
            )}
          </div>
          <div>
            <dt>First seen</dt>
            <dd>{node.first_seen_at ? formatDate(node.first_seen_at) : 'Never'}</dd>
            {oldest && <dd className="sub">{oldest.source_title}</dd>}
          </div>
          <div>
            <dt>Last seen</dt>
            <dd>{node.last_seen_at ? formatDate(node.last_seen_at) : 'Never'}</dd>
            {newest && <dd className="sub">{newest.source_title}</dd>}
          </div>
        </dl>
      )}

      {node && node.relationships.length > 0 && (
        <section aria-label="Related" className="panel-section">
          <h3>Related</h3>
          {unseen > 0 && (
            <p className="muted" data-testid="related-hidden">
              {unseen} more {unseen === 1 ? 'is' : 'are'} switched off under Connections.
            </p>
          )}
          {groupRelationships(related).map(([heading, items]) => (
            <div key={heading} className="related-group">
              <h4>{heading}</h4>
              <ul>
                {items.map((relationship) => (
                  <li key={relationship.edge_id}>
                    <button
                      type="button"
                      className={`chip${relationship.is_hypothesis ? ' hypothesis' : ''}`}
                      onClick={() => onSelectNode(relationship.other.id)}
                    >
                      <span style={{ color: colourOf?.(relationship.other.id) }}>
                        <Icon name={typeIcon(relationship.other.type)} size={14} />
                      </span>
                      {relationship.other.name}
                    </button>
                    {node && chapter && chaptersOf(node, relationship).length === 0 && (
                      <span className="tag">{CHAPTER_NAMES[leadsTo(relationship, chapter)]}</span>
                    )}
                    {relationship.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
                    {relationship.valid_to && <span className="tag">until {formatDate(relationship.valid_to)}</span>}
                    <button
                      type="button"
                      className="linklike muted"
                      onClick={() => onSelectEdge(relationship.edge_id)}
                    >
                      why?
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {CHAPTERS.filter((one) => elsewhere.has(one)).map((one) => (
            <div key={one} className="related-group related-elsewhere">
              <h4>
                <button type="button" className="linklike" onClick={() => onSlide?.(one)}>
                  In {CHAPTER_NAMES[one].toLowerCase()}
                </button>
              </h4>
              <p>
                {(elsewhere.get(one) ?? []).map((item) => item.other.name).join(' · ')}
              </p>
            </div>
          ))}
        </section>
      )}

      {node && !node.is_self && onPlaced && (
        <WhenWasThis key={`${node.id}:${node.placed_by}:${node.chapters.join()}`} node={node} onPlaced={onPlaced} />
      )}

      <section aria-label="Quotes" className="panel-section">
        <div className="section-head">
          <h3>Quotes</h3>
          {quotes.length > 0 && (
            <span className="muted">
              {supports} support · {quotes.length - supports} contradict · newest first
            </span>
          )}
        </div>
        <audio
          ref={audio}
          onPause={() => setPlaying(null)}
          onTimeUpdate={(event) => {
            const element = event.currentTarget
            if (stopAt.current != null && element.currentTime >= stopAt.current) {
              element.pause()
              stopAt.current = null
            }
          }}
        />
        {audioError && (
          <p role="alert" className="error">
            The recording could not be played.
          </p>
        )}
        {removal.error && (
          <p role="alert" className="error">
            {removal.error.message}
          </p>
        )}
        {quotes.length === 0 && <p className="muted">Nothing has been said about this yet.</p>}
        {grouped.map(([heading, items]) => (
          <Fragment key={heading ?? 'all'}>
            {heading && <h4 className="quotes-when">{heading}</h4>}
            <ul className="quotes">
              {items.map((item) => (
                <li key={item.id} className={`quote stance-${item.stance}`}>
                  <div className="quote-head">
                    <p className="quote-meta">
                      <span className={`speaker speaker-${item.speaker_role}`}>{SPEAKERS[item.speaker_role]}</span>
                      <span>{formatDate(item.said_at)}</span>
                      <span className="quote-source">
                        <Icon name={item.audio_media_id ? 'waveform' : 'page'} size={14} />
                        {item.source_title}
                      </span>
                    </p>
                    <p className="quote-tags">
                      <span className={`stance stance-${item.stance}`}>
                        <Icon name={item.stance === 'supports' ? 'supports' : 'contradicts'} size={14} />
                        {item.stance === 'supports' ? 'Supports' : 'Contradicts'}
                      </span>
                      <span className={`tag basis-${item.basis}`}>
                        {item.basis === 'explicit' ? 'Said directly' : 'Implied'}
                      </span>
                      {item.chapters.map((one) => (
                        <span key={one} className="tag about">
                          {CHAPTER_NAMES[one]}
                        </span>
                      ))}
                    </p>
                  </div>
                  <blockquote>“{item.quote}”</blockquote>
                  <div className="quote-actions">
                    {item.audio_media_id && (
                      <button type="button" className="play" onClick={() => play(item)}>
                        <span className="play-dot">
                          <Icon name={playing === item.id ? 'pause' : 'play'} size={14} />
                        </span>
                        {playing === item.id ? 'Pause' : `Play from ${formatTime(item.start_ms)}`}
                      </button>
                    )}
                    <Link to={transcriptLink(item.source_id, item.segment_id, item.statement_id)} className="to-transcript">
                      Open in transcript
                      <Icon name="arrow" size={15} />
                    </Link>
                    <BringToTherapy kind="statement" id={item.statement_id} name="this quote" />
                    <button
                      type="button"
                      className="linklike muted"
                      onClick={() => removeQuote(item)}
                      disabled={removing !== null}
                    >
                      {removing === item.id ? 'Removing…' : 'Remove this quote'}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Fragment>
        ))}
      </section>
    </aside>
  )
}

/** "Hypothesis: nobody has said this directly." with its first word set apart. */
