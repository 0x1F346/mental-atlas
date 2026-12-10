import { useState } from 'react'

import { api, unwrap, type Journey, type JourneyEdit } from '../api/client'
import { day, said } from './labels'
import Notes from './Notes'

interface Props {
  journey: Journey
  onChange: (journey: Journey) => void
  onRefresh: () => void
}

/**
 * The days after (plan v2 section 9.8): notes of the owner's own, a mark on the ones
 * to bring to therapy, and the choice of whether Ljós may ask about these days.
 */
export default function Integration({ journey, onChange, onRefresh }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const open = journey.stage === 'integrating'

  async function send(body: JourneyEdit) {
    setBusy(true)
    setError(null)
    try {
      onChange(unwrap(await api.PATCH('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journey.id } }, body })))
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {journey.started_at && (
        <p className="muted">
          Held on {day(journey.started_at)}
          {journey.sitter_name && ` · ${journey.sitter_name} sat with you`}
        </p>
      )}
      {journey.intention && (
        <section aria-labelledby="journey-intention-heading" className="therapy-section">
          <h2 id="journey-intention-heading">The intention you wrote</h2>
          <p className="journey-written">{journey.intention}</p>
        </section>
      )}
      <Notes
        journey={journey}
        heading="Notes"
        prompt={open ? 'A note on the days after' : undefined}
        flags
        onChange={onRefresh}
      />
      {journey.for_therapy > 0 && (
        <p className="muted">
          {journey.for_therapy === 1 ? 'One note is' : `${journey.for_therapy} notes are`} marked to bring to therapy. They are listed on the
          Therapy page.
        </p>
      )}
      {open && (
        <section aria-labelledby="journey-ljos-heading" className="therapy-section">
          <h2 id="journey-ljos-heading">Ljós and these days</h2>
          <label className="journey-flag">
            <input type="checkbox" checked={journey.follow_up} disabled={busy} onChange={() => send({ follow_up: !journey.follow_up })} />
            Let Ljós ask how the days since have been
          </label>
          <p className="muted">
            Off unless you turn it on. For two weeks he is then told that a planned session ended and how many days ago, and nothing else:
            not its name, not your intention, not your notes. He gives no advice on it.
          </p>
        </section>
      )}
      <section aria-labelledby="journey-close-heading" className="therapy-section">
        <h2 id="journey-close-heading">{open ? 'When these days are done' : 'Closed'}</h2>
        <div className="row">
          {open ? (
            <button type="button" className="quiet" disabled={busy} onClick={() => send({ stage: 'closed' })}>
              Close this journey
            </button>
          ) : (
            <button type="button" className="quiet" disabled={busy} onClick={() => send({ stage: 'integrating' })}>
              Open it again
            </button>
          )}
        </div>
      </section>
    </>
  )
}
