import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, type TherapyFlag } from '../api/client'
import { transcriptLink } from '../sources/transcriptLink'
import { refreshFlags, removeFlag, useFlags } from './flags'

const KIND_LABELS: Record<TherapyFlag['target_kind'], string> = {
  node: 'Concept',
  edge: 'Relationship',
  statement: 'Something said',
  derived: 'Found by the atlas',
  insight: 'A line of a session summary',
}
const REVIEW_KINDS = ['weekly_review', 'monthly_review']
const inReview = (flag: TherapyFlag) => flag.target_kind === 'insight' && REVIEW_KINDS.includes(flag.insight_kind ?? '')
const labelOf = (flag: TherapyFlag) => (inReview(flag) ? 'A line of a review' : KIND_LABELS[flag.target_kind])
const ROLE_LABELS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const

/** Where a flagged thing can be opened, when it has a place. */
function placeOf(flag: TherapyFlag): string | null {
  if (inReview(flag)) return `/reviews/${flag.target_id}`
  if (flag.source_id && flag.segment_id) {
    return transcriptLink(flag.source_id, flag.segment_id, flag.target_kind === 'statement' ? flag.target_id : null)
  }
  if (flag.node_id) return `/atlas?node=${flag.node_id}${flag.edge_id ? `&edge=${flag.edge_id}` : ''}`
  if (flag.source_id) return `/sources/${flag.source_id}`
  return null
}

/** What the owner flagged to bring to therapy, with their own note on each. */
export default function FlagList() {
  const flags = useFlags()
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await refreshFlags()
      return true
    } catch {
      setError('That did not save.')
      return false
    }
  }

  return (
    <section aria-labelledby="flags-heading" className="therapy-section">
      <h2 id="flags-heading">To bring up</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {flags !== null && flags.length === 0 && (
        <p className="muted">
          Nothing is flagged. “Flag for therapy” is on every concept, quote and pattern in your atlas, and on each line
          of a session’s summary or a review.
        </p>
      )}
      <ul className="therapy-list" aria-label="Flagged to bring up">
        {(flags ?? []).map((flag) => (
          <FlagRow key={flag.id} flag={flag} run={run} />
        ))}
      </ul>
    </section>
  )
}

function FlagRow({ flag, run }: { flag: TherapyFlag; run: (action: () => Promise<unknown>) => Promise<boolean> }) {
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState(flag.note)
  const path = { flag_id: flag.id }
  const place = placeOf(flag)

  const patch = (body: { note?: string; resolved?: boolean }) =>
    run(async () => {
      const result = await api.PATCH('/api/v1/therapy/flags/{flag_id}', { params: { path }, body })
      if (!result.response.ok) throw new Error('refused')
    })

  async function save(event: FormEvent) {
    event.preventDefault()
    if (await patch({ note })) setEditing(false)
  }

  return (
    <li className="therapy-item flag-item">
      <p className="muted flag-kind">
        {labelOf(flag)}
        {flag.speaker_role ? ` · ${ROLE_LABELS[flag.speaker_role]}` : ''}
        {flag.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
      </p>
      <p className="flag-text">
        {flag.target_kind === 'statement' ? `“${flag.text}”` : flag.text}{' '}
        {place && (
          <Link to={place} className="flag-open">
            Open
          </Link>
        )}
      </p>
      {editing ? (
        <form className="stack" onSubmit={save}>
          <label>
            Why you want to bring it up
            <textarea rows={3} value={note} maxLength={1000} onChange={(event) => setNote(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit">Save</button>
            <button type="button" className="quiet" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          {flag.note && <p className="therapy-notes">{flag.note}</p>}
          <div className="row therapy-actions">
            <button type="button" className="small" onClick={() => patch({ resolved: true })}>
              Brought up
            </button>
            <button type="button" className="quiet small" onClick={() => setEditing(true)}>
              {flag.note ? 'Change the note' : 'Add a note'}
            </button>
            <button type="button" className="quiet small" onClick={() => run(() => removeFlag(flag.id))}>
              Take the flag off
            </button>
          </div>
        </>
      )}
    </li>
  )
}
