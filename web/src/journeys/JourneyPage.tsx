import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, unwrap, type Journey } from '../api/client'
import Integration from './Integration'
import { said, STAGE_LABELS } from './labels'
import Notes from './Notes'
import Preparation from './Preparation'

/** One journey: what was prepared, and the days after. In session it is the session screen. */
export default function JourneyPage() {
  const { journeyId = '' } = useParams()
  const navigate = useNavigate()
  const [journey, setJourney] = useState<Journey | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journeyId } } })
      .then((result) => !cancelled && setJourney(unwrap(result)))
      .catch(() => !cancelled && setError('Could not load this journey.'))
    return () => {
      cancelled = true
    }
  }, [journeyId, version])

  // In session there is one screen, and it is not this one.
  useEffect(() => {
    if (journey?.stage === 'in_session') navigate(`/journeys/${journey.id}/session`, { replace: true })
  }, [journey, navigate])

  async function remove() {
    if (!journey) return
    if (!window.confirm(`Remove ${journey.title}? The notes you wrote around it stay: each is a source of its own.`)) return
    try {
      const answer = await api.DELETE('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journey.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
      navigate('/journeys')
    } catch (failure) {
      setError(said(failure, 'Could not remove it.'))
    }
  }

  const preparing = journey?.stage === 'preparing' || journey?.stage === 'ready'
  return (
    <main className="page therapy-page journeys-page">
      <p>
        <Link to="/journeys">All journeys</Link>
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {journey && journey.stage !== 'in_session' && (
        <>
          <h1>{journey.title}</h1>
          <p className="lede">{STAGE_LABELS[journey.stage]}</p>
          {preparing && (
            <>
              <Preparation key={`${journey.id}-${journey.stage}`} journey={journey} onChange={setJourney} />
              <Notes journey={journey} heading="Notes before" prompt="A note while preparing" onChange={refresh} />
            </>
          )}
          {!preparing && <Integration journey={journey} onChange={setJourney} onRefresh={refresh} />}
          <p>
            <button type="button" className="quiet small danger" onClick={remove}>
              Remove this journey
            </button>
          </p>
        </>
      )}
    </main>
  )
}
