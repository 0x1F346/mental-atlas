import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Journey } from '../api/client'

/**
 * On the therapy page: the journeys that hold notes the owner marked to bring. Only
 * the journey's name and a count; the notes are read on the journey's own page.
 * Nothing when there are none.
 */
export default function ForTherapy() {
  const [journeys, setJourneys] = useState<Journey[]>([])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/journeys')
      .then((result) => {
        const listed = unwrap(result).journeys
        if (!cancelled && Array.isArray(listed)) setJourneys(listed.filter((journey) => journey.for_therapy > 0))
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  if (journeys.length === 0) return null
  return (
    <section aria-labelledby="journey-therapy-heading" className="therapy-section">
      <h2 id="journey-therapy-heading">From a journey</h2>
      <ul className="therapy-list" aria-label="Notes from a journey to bring">
        {journeys.map((journey) => (
          <li key={journey.id} className="therapy-item">
            <Link to={`/journeys/${journey.id}`}>{journey.title}</Link>
            <span className="muted"> · {journey.for_therapy === 1 ? 'one note' : `${journey.for_therapy} notes`} you marked to bring</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
