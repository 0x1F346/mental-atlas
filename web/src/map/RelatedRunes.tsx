import { useEffect, useState } from 'react'

import { Icon, typeIcon } from '../icons'
import { formatDate } from '../sources/labels'
import { CHAPTER_NAMES, CHAPTERS, chaptersOf, leadsTo } from './chapters'
import Fold from './Fold'
import GuessBadge from './GuessBadge'
import { groupRelated } from './relationships'
import type { Chapter, NodeDetail, Relationship } from './types'

/** How many of one kind are shown before the rest is asked for. */
const FIRST = 6

interface Props {
  node: NodeDetail
  /** Relationship types switched off on the map; they are left out here too. */
  hiddenTypes?: ReadonlySet<string>
  chapter: Chapter | null
  colourOf?: (id: string) => string | undefined
  onSelectNode: (id: string) => void
  /** Rests on a rune in the sky, as the pointer would; null lets it go. */
  onPoint?: (id: string | null) => void
  onSlide?: (to: Chapter) => void
}

/** What a rune is tied to, under headings that say how, each lit in the sky while it is pointed at. */
export default function RelatedRunes({ node, hiddenTypes, chapter, colourOf, onSelectNode, onPoint, onSlide }: Props) {
  const [whole, setWhole] = useState<ReadonlySet<string>>(new Set())
  const shown = node.relationships.filter((item) => !hiddenTypes?.has(item.type))
  const unseen = node.relationships.length - shown.length
  // On a chapter: what is connected here, then what each other chapter connects it to.
  const elsewhere = new Map<Chapter, Relationship[]>()
  const related = shown.filter((item) => {
    if (!chapter) return true
    const chapters = chaptersOf(node, item)
    if (chapters.length === 0 || chapters.includes(chapter)) return true
    for (const one of chapters) elsewhere.set(one, [...(elsewhere.get(one) ?? []), item])
    return false
  })

  // A card that closes under the pointer lets go of what it was resting on.
  useEffect(() => () => onPoint?.(null), [onPoint])

  function chip(relationship: Relationship) {
    const { other } = relationship
    return (
      <li key={relationship.edge_id}>
        <button
          type="button"
          className="chip rune-chip"
          onClick={() => {
            onPoint?.(null)
            onSelectNode(other.id)
          }}
          onPointerEnter={() => onPoint?.(other.id)}
          onPointerLeave={() => onPoint?.(null)}
          onFocus={() => onPoint?.(other.id)}
          onBlur={() => onPoint?.(null)}
        >
          <span style={{ color: colourOf?.(other.id) }}>
            <Icon name={typeIcon(other.type)} size={15} />
          </span>
          {other.name}
          {relationship.is_hypothesis && <GuessBadge says={relationship.status_line} />}
        </button>
        {chapter && chaptersOf(node, relationship).length === 0 && (
          <span className="tag">{CHAPTER_NAMES[leadsTo(relationship, chapter)]}</span>
        )}
        {relationship.valid_to && <span className="tag">until {formatDate(relationship.valid_to)}</span>}
      </li>
    )
  }

  return (
    <Fold title="Related Runes" name="related" count={shown.length}>
      {unseen > 0 && (
        <p className="muted" data-testid="related-hidden">
          {unseen} more {unseen === 1 ? 'is' : 'are'} switched off under Connections.
        </p>
      )}
      {groupRelated(related, node).map(([heading, items]) => {
        const rest = whole.has(heading) ? 0 : items.length - FIRST
        // One more is shown rather than asked for.
        const some = rest > 1 ? items.slice(0, FIRST) : items
        return (
          <div key={heading} className="related-group">
            <h4>{heading}</h4>
            <ul>{some.map(chip)}</ul>
            {rest > 1 && (
              <button type="button" className="linklike muted" onClick={() => setWhole(new Set([...whole, heading]))}>
                Show {rest} more
              </button>
            )}
          </div>
        )
      })}
      {CHAPTERS.filter((one) => elsewhere.has(one)).map((one) => (
        <div key={one} className="related-group related-elsewhere">
          <h4>
            <button type="button" className="linklike" onClick={() => onSlide?.(one)}>
              In {CHAPTER_NAMES[one].toLowerCase()}
            </button>
          </h4>
          <p>{(elsewhere.get(one) ?? []).map((item) => item.other.name).join(' · ')}</p>
        </div>
      ))}
    </Fold>
  )
}
