import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Recommendation } from '../api/client'
import { KIND_LABELS, OUTCOME_LINES, said } from './labels'

const POLL_MS = 2000

/**
 * Titles suggested from the atlas (plan v2 section 9.10). Each was looked up before it
 * was shown, and each says which atlas items prompted it. The owner saves or dismisses.
 */
export default function Recommendations({ onSaved }: { onSaved: () => void }) {
  const [list, setList] = useState<Recommendation[]>([])
  const [suggesting, setSuggesting] = useState(false)
  const [outcome, setOutcome] = useState<string | null>(null)
  const [asked, setAsked] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/recommendations')
      .then((result) => {
        if (cancelled) return
        const found = unwrap(result)
        setList(found.recommendations)
        setSuggesting(found.suggesting)
        setOutcome(found.last_outcome)
      })
      .catch(() => !cancelled && setError('Could not load the suggestions.'))
    return () => {
      cancelled = true
    }
  }, [version])

  // While the worker is making them, look again.
  useEffect(() => {
    if (!suggesting) return
    const timer = setTimeout(() => setVersion((value) => value + 1), POLL_MS)
    return () => clearTimeout(timer)
  }, [suggesting, version])

  async function suggest() {
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/recommendations'))
      setAsked(true)
      setSuggesting(true)
      // Read again from now. An answer still on its way from before the asking is
      // dropped, so it cannot say that nothing is being made and stop the looking.
      setVersion((value) => value + 1)
    } catch (failure) {
      setError(said(failure, 'Could not ask for suggestions.'))
    }
  }

  async function answer(recommendation: Recommendation, action: 'save' | 'dismiss') {
    setError(null)
    try {
      unwrap(
        await api.POST('/api/v1/recommendations/{recommendation_id}', {
          params: { path: { recommendation_id: recommendation.id } },
          body: { action },
        }),
      )
      setList((before) => before.filter((one) => one.id !== recommendation.id))
      if (action === 'save') onSaved()
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    }
  }

  return (
    <section aria-labelledby="library-suggested-heading" className="therapy-section">
      <h2 id="library-suggested-heading">Suggested from your atlas</h2>
      <p className="muted">
        A model proposes titles from what keeps coming up in your atlas. Each title is looked up before it is shown here, and each
        says what prompted it. These are suggestions, not advice.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {list.length > 0 && (
        <ul className="therapy-list" aria-label="Suggestions">
          {list.map((recommendation) => (
            <li key={recommendation.id} className="therapy-item">
              <p className="med-what">
                <span className="med-name">{recommendation.title}</span>
                <span className="muted">
                  {' '}
                  · {recommendation.creator} · {KIND_LABELS[recommendation.kind]}
                </span>
              </p>
              <p>
                <span className="tag hypothesis">AI’s suggestion</span> {recommendation.reason}
              </p>
              <p className="muted">Suggested because of:</p>
              <ul className="chips" aria-label={`What prompted ${recommendation.title}`}>
                {recommendation.cited.map((item) => (
                  <li key={item.id}>
                    <Link className="chip concept-chip" to={`/atlas?node=${item.id}`}>
                      {item.name}
                    </Link>
                    {item.is_hypothesis && <span className="muted"> {item.status_line}</span>}
                  </li>
                ))}
              </ul>
              <div className="row">
                <button type="button" className="small" aria-label={`Save ${recommendation.title}`} onClick={() => answer(recommendation, 'save')}>
                  Save to my library
                </button>
                <button
                  type="button"
                  className="quiet small"
                  aria-label={`Dismiss ${recommendation.title}`}
                  onClick={() => answer(recommendation, 'dismiss')}
                >
                  Dismiss
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {suggesting ? (
        <p role="status">Looking for titles…</p>
      ) : (
        <>
          {asked && list.length === 0 && outcome && OUTCOME_LINES[outcome] && <p role="status">{OUTCOME_LINES[outcome]}</p>}
          <p>
            <button type="button" className="quiet small" onClick={suggest}>
              Suggest some
            </button>
          </p>
        </>
      )}
    </section>
  )
}
