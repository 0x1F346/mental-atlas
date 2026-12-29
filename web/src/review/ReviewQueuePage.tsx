import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type ReviewQueueItem } from '../api/client'
import { formatDate, KIND_LABELS } from '../sources/labels'

/** Sources whose extraction has finished and is waiting for the owner before commit. */
export default function ReviewQueuePage() {
  const [queue, setQueue] = useState<ReviewQueueItem[] | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    api
      .GET('/api/v1/review')
      .then((result) => setQueue(unwrap(result)))
      .catch(() => setError(true))
  }, [])

  return (
    <main className="page review-queue">
      <h1>Review</h1>
      <p className="lede">
        Nothing enters your atlas until you have seen it. Each source below has finished extraction and is
        waiting for you.
      </p>
      {error && (
        <p role="alert" className="error">
          Could not load the review queue.
        </p>
      )}
      {queue?.length === 0 && <p className="muted">Nothing is waiting for review.</p>}
      <p className="muted">
        <Link to="/review/quality">How much you have changed so far, and a report to share</Link>
      </p>
      <ul className="source-list">
        {queue?.map((item) => (
          <li key={item.source_id}>
            <Link to={`/review/${item.source_id}`} className="source-card">
              <span className="source-card-text">
                <span className="source-card-title">{item.title}</span>
                <span className="source-card-meta">
                  {KIND_LABELS[item.kind]} · {formatDate(item.occurred_at)} · {item.total > 0 ? `${item.decided} of ${item.total} decided` : 'Nothing to decide'}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  )
}
