import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { api, unwrap, type Journey } from '../api/client'
import { day, said, STAGE_LABELS } from './labels'

/**
 * Journeys (plan v2 section 9.8): planned psychedelic or other intensive sessions.
 * The app helps with preparing and with the days after. It gives no advice on the
 * session itself, and Ljós is away while one is in session.
 */
export default function JourneysPage() {
  const navigate = useNavigate()
  const [journeys, setJourneys] = useState<Journey[] | null>(null)
  const [title, setTitle] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/journeys')
      .then((result) => !cancelled && setJourneys(unwrap(result).journeys))
      .catch(() => !cancelled && setError('Could not load this page.'))
    return () => {
      cancelled = true
    }
  }, [])

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    setError(null)
    try {
      const made = unwrap(await api.POST('/api/v1/journeys', { body: { title } }))
      navigate(`/journeys/${made.id}`)
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
      setBusy(false)
    }
  }

  return (
    <main className="page therapy-page journeys-page">
      <h1>Journeys</h1>
      <p className="lede">
        For a planned psychedelic or other intensive session. This is a place to prepare and to gather the days after. It gives no
        advice on the session itself, and Ljós is away while one is in session.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {journeys && journeys.length > 0 && (
        <ul className="therapy-list" aria-label="Your journeys">
          {journeys.map((journey) => (
            <li key={journey.id} className="therapy-item">
              <p className="med-what">
                <Link to={journey.stage === 'in_session' ? `/journeys/${journey.id}/session` : `/journeys/${journey.id}`} className="med-name">
                  {journey.title}
                </Link>
              </p>
              <p className="muted">
                {STAGE_LABELS[journey.stage]}
                {journey.planned_for && journey.stage !== 'closed' && !journey.started_at && ` · planned for ${day(journey.planned_for)}`}
                {journey.started_at && ` · ${day(journey.started_at)}`}
              </p>
            </li>
          ))}
        </ul>
      )}
      <section aria-labelledby="journey-new-heading" className="therapy-section">
        <h2 id="journey-new-heading">Plan one</h2>
        <form className="stack med-add" onSubmit={add} aria-label="Plan a journey">
          <label>
            A name for it
            <input type="text" value={title} maxLength={120} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !title.trim()}>
              Start preparing
            </button>
          </div>
        </form>
      </section>
    </main>
  )
}
