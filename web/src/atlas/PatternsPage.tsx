import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type BlindSpot, type Pattern, type Tension } from '../api/client'
import { BlindSpotCard, PatternCard, TensionCard } from './DerivedCards'

interface Found {
  patterns: Pattern[]
  tensions: Tension[]
  blindSpots: BlindSpot[]
}

/** What the analysis jobs found in the atlas: patterns, tensions and blind spots, each with its label. */
export default function PatternsPage() {
  const [found, setFound] = useState<Found | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([api.GET('/api/v1/patterns'), api.GET('/api/v1/tensions'), api.GET('/api/v1/blind-spots')])
      .then(([patterns, tensions, blindSpots]) => {
        if (cancelled) return
        setFound({ patterns: unwrap(patterns), tensions: unwrap(tensions), blindSpots: unwrap(blindSpots) })
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="page patterns-page">
      <h1>Patterns</h1>
      <p className="lede">
        Worked out from what is in your <Link to="/atlas">atlas</Link>. Nobody said these as they stand here: each one is
        a reading of things you or your therapist did say, and each opens to those quotes.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load the patterns.
        </p>
      )}
      {found && (
        <>
          <section aria-labelledby="patterns-heading">
            <h2 id="patterns-heading">Patterns</h2>
            <p className="muted">A sequence seen in the same order in events from two or more sources.</p>
            {found.patterns.length === 0 && <p className="muted">None found yet.</p>}
            <div className="derived-cards">
              {found.patterns.map((pattern) => (
                <PatternCard key={pattern.id} pattern={pattern} />
              ))}
            </div>
          </section>
          <section aria-labelledby="tensions-heading">
            <h2 id="tensions-heading">Tensions</h2>
            <p className="muted">Two things that pull against each other, or one thing said both ways.</p>
            {found.tensions.length === 0 && <p className="muted">None found yet.</p>}
            <div className="derived-cards">
              {found.tensions.map((tension) => (
                <TensionCard key={tension.id} tension={tension} />
              ))}
            </div>
          </section>
          <section aria-labelledby="blind-spots-heading">
            <h2 id="blind-spots-heading">Blind spots</h2>
            <p className="muted">
              Something that has come up in two or more sources and that you have not said yourself.
            </p>
            {found.blindSpots.length === 0 && <p className="muted">None found yet.</p>}
            <div className="derived-cards">
              {found.blindSpots.map((spot) => (
                <BlindSpotCard key={spot.id} spot={spot} />
              ))}
            </div>
          </section>
        </>
      )}
    </main>
  )
}
