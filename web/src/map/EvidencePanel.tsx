import { useState } from 'react'

import { LIFE_AREA_LABELS } from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import AskLjos from '../ljos/AskLjos'
import { formatDate } from '../sources/labels'
import BringToTherapy from '../therapy/BringToTherapy'
import { NOTICED_LABELS, TYPE_LABELS } from './appearance'
import type { Lens } from './lens'
import ItemControls, { type Mode } from './ItemControls'
import { labelValue } from './labels'
import { namesToShow, relationshipOf } from './people'
import Quotes from './Quotes'
import RelatedRunes from './RelatedRunes'
import StandingMark from './StandingMark'
import type { Chapter, Evidence, Landmark, NodeDetail } from './types'
import WhenWasThis from './WhenWasThis'

interface Props {
  /** The selected concept; null when a relationship line is selected instead. */
  node: NodeDetail | null
  evidence: Evidence
  onSelectNode: (id: string) => void
  onClose: () => void
  /** Every concept on the map, for choosing where to merge. */
  landmarks: Landmark[]
  /** Called once the worker has applied an owner's change. `gone` when the item left the map. */
  onApplied: (gone: boolean) => void
  /** Relationship types switched off on the map; they are left out of Related Runes too. */
  hiddenTypes?: ReadonlySet<string>
  /** Start choosing a second concept, to see what connects the two. */
  onCompare?: () => void
  /** Rests on a rune in the sky, as the pointer would; null lets it go. */
  onPoint?: (id: string | null) => void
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

/** The card of a rune, or of one relationship: what it is, what it is tied to, and what was said. */
export default function EvidencePanel({
  node,
  evidence,
  onSelectNode,
  onClose,
  landmarks,
  onApplied,
  hiddenTypes,
  onCompare,
  onPoint,
  lens,
  colourOf,
  chapter = null,
  onSlide,
  onPlaced,
}: Props) {
  // Which of the owner's tools is open. Another card starts with none.
  const target = `${evidence.target_kind}:${evidence.target_id}`
  const [open, setOpen] = useState<{ target: string; mode: Mode }>({ target, mode: null })
  const mode = open.target === target ? open.mode : null
  const setMode = (next: Mode) => setOpen({ target, mode: next })

  // The owner's own rune is not a subject: everything is about it.
  const ownRune = landmarks.some((mark) => mark.is_self && mark.id === evidence.target_id)
  const bySaying = [...evidence.items].sort((a, b) => Date.parse(a.said_at) - Date.parse(b.said_at))
  const oldest = bySaying[0]
  const newest = bySaying.at(-1)
  const sourceCount = new Set(evidence.items.map((item) => item.source_id)).size

  const relationship = node && !node.is_self ? relationshipOf(node.attributes) : null
  const otherNames = node ? namesToShow(node.aliases, relationship, node.who) : []

  return (
    <aside className="evidence-panel" aria-label="Evidence">
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind" style={{ color: node ? colourOf?.(node.id) : undefined }}>
            {node && <Icon name={typeIcon(node.type)} size={15} />}
            {node ? TYPE_LABELS[node.type] : 'Relationship'}
            {node && lens?.terms[node.type] ? ` (${lens.name}: ${lens.terms[node.type]})` : ''}
            {node?.kind ? ` · ${node.kind.replace('_', ' ')}` : ''}
            {relationship && !node?.who ? ` · ${relationship}` : ''}
            {node ? ` · ${LIFE_AREA_LABELS[node.life_area]}` : ''}
          </p>
          <div className="panel-corner">
            {node && (
              <button
                type="button"
                className="panel-edit"
                aria-pressed={mode === 'edit'}
                onClick={() => setMode(mode === 'edit' ? null : 'edit')}
              >
                <Icon name="edit" size={14} /> Edit
              </button>
            )}
            <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
              <Icon name="close" size={20} />
            </button>
          </div>
        </div>
        <div className="panel-title">
          <StandingMark status={evidence.status} line={evidence.status_line} hypothesis={evidence.is_hypothesis} />
          <h2>{evidence.title}</h2>
        </div>
        {node?.who && <p className="panel-who">{node.who}</p>}
        {((node?.labels && Object.keys(node.labels).length > 0) || evidence.is_hypothesis) && (
          <ul className="label-chips" aria-label="Labels">
            {/* A guess says so in words as well as by its sign. */}
            {evidence.is_hypothesis && <li className="label-chip label-guess">Hypothesis</li>}
            {Object.entries(node?.labels ?? {}).map(([field, value]) => (
              <li key={field} className={`label-chip label-${value}`}>
                {labelValue(value)}
              </li>
            ))}
          </ul>
        )}
        {otherNames.length > 0 && <p className="muted">Also called {otherNames.join(', ')}</p>}
        {node?.description && <p className="description">{node.description}</p>}
      </header>

      <ItemControls
        key={target}
        mode={mode}
        onMode={setMode}
        node={node}
        evidence={evidence}
        landmarks={landmarks}
        onApplied={onApplied}
      />
      <div className="panel-bring">
        {!ownRune && (
          <AskLjos
            kind={evidence.target_kind}
            id={evidence.target_id}
            name={evidence.title}
            sure={evidence.is_hypothesis ? 'a guess' : null}
          />
        )}
        <BringToTherapy kind={evidence.target_kind} id={evidence.target_id} name={evidence.title} />
        {node && onCompare && (
          <p className="panel-compare">
            <button type="button" className="linklike" onClick={onCompare}>
              Trace a connection
            </button>{' '}
            <span className="muted">or shift-click another rune</span>
          </p>
        )}
      </div>

      {node && node.relationships.length > 0 && (
        <RelatedRunes
          key={`related:${node.id}`}
          node={node}
          hiddenTypes={hiddenTypes}
          chapter={chapter}
          colourOf={colourOf}
          onSelectNode={onSelectNode}
          onPoint={onPoint}
          onSlide={onSlide}
        />
      )}

      <Quotes key={`quotes:${target}`} items={evidence.items} chapter={chapter} onRemoved={() => onApplied(false)} />

      {node && !node.is_self && onPlaced && (
        <WhenWasThis key={`${node.id}:${node.placed_by}:${node.chapters.join()}`} node={node} onPlaced={onPlaced} />
      )}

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
    </aside>
  )
}
