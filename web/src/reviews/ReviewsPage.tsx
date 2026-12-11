import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Insight } from '../api/client'
import { nameOf, type ReviewKind } from './labels'

const POLL_MS = 2000

/**
 * Reviews (plan v2 section 9.12): what came up, what changed, what was practised and
 * one thing to consider, for a week or a month. Built from the atlas on a schedule and
 * kept here; nothing is sent anywhere.
 */
export default function ReviewsPage() {
  const [reviews, setReviews] = useState<Insight[] | null>(null)
  const [building, setBuilding] = useState(false)
  const [asked, setAsked] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    async function load() {
      const listed = unwrap(await api.GET('/api/v1/reviews'))
      if (cancelled) return
      setReviews(listed.reviews)
      setBuilding(listed.building)
      if (listed.building) timer = setTimeout(() => load().catch(() => undefined), POLL_MS)
      // Opening this page is what takes the card off home, for the reviews listed here.
      else if (listed.reviews[0]) {
        api.POST('/api/v1/reviews/seen', { body: { until: listed.reviews[0].written_at } }).catch(() => undefined)
      }
    }
    load().catch(() => !cancelled && setError('Could not load your reviews.'))
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [tick])

  async function build(kind: ReviewKind) {
    setError(null)
    try {
      const listed = unwrap(await api.POST('/api/v1/reviews', { body: { kind } }))
      setReviews(listed.reviews)
      setBuilding(listed.building)
      setAsked(true)
      setTick((value) => value + 1)
    } catch {
      setError('That review could not be asked for.')
    }
  }

  return (
    <main className="page reviews-page">
      <h1>Looking back</h1>
      <p className="muted">
        A look back over a week or a month: what came up, what changed, what you practised and one thing to consider.
        Each line shows what it rests on. Reviews are built from your atlas without AI, wait here until you open them,
        and are not sent anywhere.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {building ? (
        <p role="status">A review is being built.</p>
      ) : (
        <div className="row">
          <button type="button" className="quiet" onClick={() => build('weekly_review')}>
            Review the last week now
          </button>
          <button type="button" className="quiet" onClick={() => build('monthly_review')}>
            Review the last month now
          </button>
        </div>
      )}
      {reviews !== null && reviews.length === 0 && !building && (
        <p>
          {asked
            ? 'There was nothing in that time to review.'
            : 'There is no review yet. One is built each Monday when there is something to look back on.'}
        </p>
      )}
      <ul className="therapy-list" aria-label="Reviews">
        {(reviews ?? []).map((review) => (
          <li key={review.id}>
            <Link to={`/reviews/${review.id}`}>{nameOf(review)}</Link>
          </li>
        ))}
      </ul>
      <p className="muted">
        When reviews are built is in <Link to="/settings">Settings</Link>.
      </p>
    </main>
  )
}
