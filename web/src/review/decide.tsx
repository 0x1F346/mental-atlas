import { useContext, useState } from 'react'

import { ApiFailure, type DecisionIn, type ReviewDecision } from '../api/client'
import { REASON_LABELS, VERDICT_LABELS } from './labels'
import { NoteContext, NoteForm } from './Note'

type Reason = keyof typeof REASON_LABELS
export type DecisionBody = Partial<DecisionIn> & Pick<DecisionIn, 'verdict'>
export type Decide = (key: string, body: DecisionBody) => Promise<void>

export function DecisionBadge({ decision }: { decision: ReviewDecision | null }) {
  if (!decision) return <span className="tag">Not decided</span>
  return (
    <span className={`tag verdict-${decision.verdict}`} data-testid="verdict">
      {VERDICT_LABELS[decision.verdict]}
      {decision.as_new ? ' as new' : ''}
      {decision.reason ? ` · ${REASON_LABELS[decision.reason]}` : ''}
      {decision.carried ? ' · from before' : ''}
    </span>
  )
}

interface Props {
  itemKey: string
  /** The item, as a reader of the buttons alone would need it said. */
  label: string
  decide: Decide
  /** The owner's words on it, if they wrote any. */
  note: string | null
  /** What approving does, in one line under the buttons. */
  does: string
  /** What the buttons say, when "Approve" and "Reject" would not say it. */
  approve?: string
  reject?: string
  /** Opens and closes the item's own form. Left out for what cannot be edited here. */
  onEdit?: () => void
  rejectWarning?: string
  /** What would join a rune that is there can become one of its own instead. */
  canBeNew?: boolean
}

/** Approve, edit and reject, shared by every kind of item. */
export function Actions({ itemKey, label, decide, note, does, approve, reject, onEdit, rejectWarning, canBeNew = false }: Props) {
  const canNote = useContext(NoteContext) !== null
  const [noting, setNoting] = useState(false)
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState<Reason | ''>('')
  const [error, setError] = useState<string | null>(null)

  async function run(body: DecisionBody) {
    setError(null)
    try {
      await decide(itemKey, body)
      setRejecting(false)
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save the decision.')
    }
  }

  return (
    <div className="review-actions">
      <div className="row">
        <button
          type="button"
          className="quiet small"
          aria-label={approve ? undefined : `Approve ${label}`}
          onClick={() => run({ verdict: 'approved' })}
        >
          {approve ?? 'Approve'}
        </button>
        {canBeNew && (
          <button
            type="button"
            className="quiet small"
            aria-label={`Make new rune of ${label}`}
            onClick={() => run({ verdict: 'approved', as_new: true })}
          >
            Make new rune
          </button>
        )}
        {onEdit && (
          <button type="button" className="quiet small" aria-label={`Edit ${label}`} onClick={onEdit}>
            Edit
          </button>
        )}
        <button
          type="button"
          className="quiet small danger"
          aria-label={reject ? undefined : `Reject ${label}`}
          onClick={() => setRejecting(!rejecting)}
        >
          {reject ?? 'Reject'}
        </button>
        {canNote && (
          <button
            type="button"
            className="quiet small"
            aria-label={`${note ? 'Change the note' : 'Add a note'} on ${label}`}
            aria-expanded={noting}
            onClick={() => setNoting(!noting)}
          >
            {note ? 'Change note' : 'Add a note'}
          </button>
        )}
      </div>
      <p className="muted review-does">{does}</p>
      {noting && <NoteForm itemKey={itemKey} label={label} note={note} close={() => setNoting(false)} />}
      {note && !noting && (
        <p className="review-note">
          <span className="tag">Your note</span> {note}
        </p>
      )}
      {rejecting && (
        <div className="row review-reject">
          <label className="inline">
            Why
            <select value={reason} onChange={(event) => setReason(event.target.value as Reason | '')}>
              <option value="">No reason given</option>
              {Object.entries(REASON_LABELS).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          {rejectWarning && <p className="muted">{rejectWarning}</p>}
          <button
            type="button"
            className="small danger"
            aria-label={`Confirm rejecting ${label}`}
            onClick={() => run({ verdict: 'rejected', reason: reason || null })}
          >
            {reject ?? 'Reject'}
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  )
}
