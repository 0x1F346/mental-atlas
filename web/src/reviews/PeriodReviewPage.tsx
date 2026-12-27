import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, unwrap, type Insight, type InsightParagraph } from '../api/client'
import { transcriptLink } from '../sources/transcriptLink'
import BringToTherapy from '../therapy/BringToTherapy'
import { addFlag, flagOn, useFlags } from '../therapy/flags'
import { day, nameOf, SECTIONS } from './labels'

const ROLE_LABELS = {
  self: 'Me',
  therapist: 'My therapist',
  other: 'Someone else',
} as const
type Cited = InsightParagraph['cited'][number]

/** One review, in its four parts, each line with what it rests on. */
export default function PeriodReviewPage() {
  const { reviewId = '' } = useParams()
  const [review, setReview] = useState<Insight | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const flags = useFlags()

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/insights/{insight_id}', {
        params: { path: { insight_id: reviewId } },
      })
      .then((result) => {
        if (cancelled) return
        const opened = unwrap(result)
        setReview(opened)
        // Opening a review from home takes it, and those before it, off home.
        api.POST('/api/v1/reviews/seen', { body: { until: opened.written_at } }).catch(() => undefined)
      })
      .catch(() => !cancelled && setError('Could not load this review.'))
    return () => {
      cancelled = true
    }
  }, [reviewId])

  if (error) {
    return (
      <main className="page">
        <p role="alert" className="error">
          {error}
        </p>
        <Link to="/reviews">All reviews</Link>
      </main>
    )
  }
  if (!review) return <main className="page" aria-busy="true" />

  const unflagged = review.paragraphs.filter(
    (paragraph) => !flagOn(flags, { kind: 'insight', id: review.id, part: paragraph.index }),
  )

  /** M28-T4: the whole review becomes notes for therapy, one flag a line. */
  async function bringAll() {
    if (!review) return
    setBusy(true)
    setError(null)
    try {
      for (const paragraph of unflagged)
        await addFlag({
          kind: 'insight',
          id: review.id,
          part: paragraph.index,
        })
    } catch {
      setError('Not every line could be flagged.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="page period-review">
      <p>
        <Link to="/reviews">All reviews</Link>
      </p>
      <h1>{nameOf(review)}</h1>
      <p className="muted">
        {review.period_from && review.period_to ? `From ${day(review.period_from)} to ${day(review.period_to)}. ` : ''}
        Built from your atlas without AI. Each line shows what it rests on.
      </p>
      {SECTIONS.map(({ key, title }) => {
        const lines = review.paragraphs.filter((paragraph) => paragraph.section === key)
        if (lines.length === 0) return null
        return (
          <section key={key} className="card stack" aria-labelledby={`review-${key}`}>
            <h2 id={`review-${key}`}>{title}</h2>
            {lines.map((paragraph) => (
              <ReviewLine key={paragraph.index} paragraph={paragraph} reviewId={review.id} />
            ))}
          </section>
        )
      })}
      {review.held_back > 0 && (
        <p className="muted" data-testid="review-held-back">
          {review.held_back === 1
            ? '1 line is not shown, because something it rested on has been deleted.'
            : `${review.held_back} lines are not shown, because something they rested on has been deleted.`}
        </p>
      )}
      {review.paragraphs.length > 0 && (
        <section className="stack" aria-label="Notes for therapy">
          <p className="muted">
            A line you flag is kept under “To bring up” in <Link to="/therapy">Therapy</Link> and goes into the brief
            before your next session.
          </p>
          {unflagged.length > 0 ? (
            <button type="button" className="quiet" onClick={bringAll} disabled={busy || flags === null}>
              Bring every line to therapy
            </button>
          ) : (
            <p role="status">Every line is flagged for therapy.</p>
          )}
        </section>
      )}
    </main>
  )
}

function place(cited: Cited): string | null {
  if (cited.kind === 'statement' && cited.source_id && cited.segment_id) {
    return transcriptLink(cited.source_id, cited.segment_id, cited.id)
  }
  if (cited.kind === 'node') return `/atlas?node=${cited.id}`
  return null
}

function ReviewLine({ paragraph, reviewId }: { paragraph: InsightParagraph; reviewId: string }) {
  const count = paragraph.cited.length
  return (
    <div className="summary-paragraph">
      <p>
        {paragraph.label === 'hypothesis' && <span className="tag hypothesis">Hypothesis</span>} {paragraph.text}
      </p>
      <details>
        <summary>{count === 1 ? 'Rests on 1 thing' : `Rests on ${count} things`}</summary>
        <ul className="summary-cited">
          {paragraph.cited.map((cited) => {
            const to = place(cited)
            return (
              <li key={`${cited.kind}:${cited.id}`}>
                {cited.speaker_role && (
                  <span className={`who speaker speaker-${cited.speaker_role}`}>{ROLE_LABELS[cited.speaker_role]}</span>
                )}
                {cited.kind === 'statement' ? <q>{cited.text}</q> : <span>{cited.text}</span>}
                {cited.status_line && <span className="muted"> {cited.status_line}</span>}
                {to && (
                  <Link to={to} className="to-transcript">
                    {cited.kind === 'statement' ? 'Open in transcript' : 'Open in atlas'}
                  </Link>
                )}
              </li>
            )
          })}
        </ul>
      </details>
      <BringToTherapy kind="insight" id={reviewId} part={paragraph.index} name="this line" />
    </div>
  )
}
