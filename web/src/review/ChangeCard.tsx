import type { ReviewChange } from '../api/client'
import { LIFE_AREA_LABELS, type LifeArea, type NodeType } from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import { TYPE_LABELS } from '../map/appearance'
import { labelValue } from '../map/labels'
import { sentenceOf } from '../map/relationships'
import { formatDate } from '../sources/labels'
import { Actions, DecisionBadge, type Decide } from './decide'
import { SPEAKERS } from './labels'

type Action = ReviewChange['action']

/** What each kind of change is called, where they are counted. */
export const CHANGE_LABELS: Record<Action, string> = {
  rename: 'Rename',
  describe: 'New description',
  move: 'Move to another part of life',
  retype: 'Another type',
  mark: 'Mark where it stands',
  end: 'End a connection',
  merge: 'Merge two runes',
  delete: 'Delete',
}

/** How a value reads: a type, a part of life and a mark have names of their own. */
function shown(action: Action, value: string | null): string {
  if (!value) return 'nothing yet'
  if (action === 'retype') return TYPE_LABELS[value as NodeType] ?? value
  if (action === 'move') return LIFE_AREA_LABELS[value as LifeArea] ?? value
  if (action === 'mark') return labelValue(value)
  return value
}

/** The change as one sentence: what a yes would do. */
export function sentence({ action, concept, relationship, after }: ReviewChange): string {
  const name = `“${concept?.name ?? 'something no longer in your atlas'}”`
  switch (action) {
    case 'rename':
      return `Call ${name} “${after}” instead`
    case 'describe':
      return `Describe ${name} differently`
    case 'move':
      return `Move ${name} to ${shown(action, after)}`
    case 'retype':
      return `Change the type of ${name} to ${shown(action, after).toLowerCase()}`
    case 'mark':
      return `Mark ${name} as ${shown(action, after).toLowerCase()}`
    case 'merge':
      return `Fold ${name} into “${after}”: they are one and the same`
    case 'delete':
      return `Delete ${name}`
    case 'end':
      return relationship
        ? `No longer so: ${sentenceOf(relationship.from_name, relationship.type, relationship.to_name)}`
        : 'End a connection that is no longer in your atlas'
  }
}

const DOES: Record<Action, string> = {
  rename: 'Approve: it gets the new name. The old one is kept as another name for it.',
  describe: 'Approve: the description is replaced. Nothing else about it changes.',
  move: 'Approve: it moves in the atlas. Its words and connections go with it.',
  retype: 'Approve: it becomes that type. Its words and connections stay.',
  mark: 'Approve: it is marked so, and stays in your atlas. What is over is drawn faintly.',
  end: 'Approve: the connection is kept as something that was so until then.',
  merge: 'Approve: the words, connections and names of both become one rune. This cannot be undone; you can split it instead.',
  delete: 'Approve: it leaves your atlas. You can restore it from Deleted.',
}

const COMPARED: ReadonlySet<Action> = new Set(['rename', 'describe', 'move', 'retype', 'mark'])

/** A change the pipeline suggests to something already in the atlas. Only a yes makes it. */
export default function ChangeCard({ change, decide }: { change: ReviewChange; decide: Decide }) {
  const { action, concept, before, after } = change
  const said = sentence(change)
  return (
    <article className={`review-item${change.decision ? ` decided-${change.decision.verdict}` : ''}`} aria-label={said}>
      <div className="review-item-head">
        <span className="kind">
          {concept && <Icon name={typeIcon(concept.type)} size={15} />} {CHANGE_LABELS[action]}
        </span>
        <DecisionBadge decision={change.decision} />
      </div>
      <h4>{said}</h4>
      {COMPARED.has(action) && (
        <dl className="review-change">
          <div>
            <dt>Now</dt>
            <dd>{shown(action, before)}</dd>
          </div>
          <div>
            <dt>Suggested</dt>
            <dd>{shown(action, after)}</dd>
          </div>
        </dl>
      )}
      {/* A bare date, read as a day on the owner's own calendar. */}
      {action === 'end' && after && <p className="muted">Until {formatDate(`${after}T00:00:00`)}</p>}
      {change.why && (
        <p className="muted">
          <span className="tag hypothesis">Suggestion</span> {change.why}
        </p>
      )}
      <ul className="quotes review-quotes">
        {change.quotes.map((quote) => (
          <li key={quote.statement_key} className="review-quote">
            <span className={`speaker speaker-${quote.speaker_role}`}>{SPEAKERS[quote.speaker_role]}</span>
            <blockquote>{quote.quote}</blockquote>
          </li>
        ))}
      </ul>
      <Actions itemKey={change.key} label={said} decide={decide} note={change.note} does={DOES[action]} />
    </article>
  )
}
