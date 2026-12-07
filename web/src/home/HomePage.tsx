import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Home } from '../api/client'
import Ljos from '../ljos/Ljos'

// Until Ljós can talk (M8) and remember (M11), his greeting is one fixed line.
const GREETING = 'Good to see you.'

/** Home: Ljós in the middle, and under him at most four cards (plan v2 section 9.1). */
export default function HomePage() {
  const [home, setHome] = useState<Home | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/home')
      .then((result) => {
        if (!cancelled) setHome(unwrap(result))
      })
      .catch(() => {
        // Home still shows Ljós and the capture button when the document cannot be read.
      })
    return () => {
      cancelled = true
    }
  }, [])

  const cards = (home?.cards ?? []).slice(0, 3)
  return (
    <main className="home">
      <Ljos state={home?.ljos.state ?? 'listening'} glow={home?.ljos.glow ?? 0.3} size={220} />
      <h1 className="home-greeting">{GREETING}</h1>
      <Link to="/talk" className="button-link home-talk">
        Talk with Ljós
      </Link>
      <ul className="home-cards" aria-label="For today">
        {cards.map((card) => (
          <li key={card.kind}>
            <Link to={card.href} className="home-card">
              <span className="home-card-title">{card.title}</span>
              {card.detail && <span className="home-card-detail">{card.detail}</span>}
            </Link>
          </li>
        ))}
        <li>
          <Link to="/sources" className="home-card home-capture">
            <span className="home-card-title">Capture something</span>
            <span className="home-card-detail">A session, a voice note or a few lines</span>
          </Link>
        </li>
      </ul>
      <Link to="/plan" className="home-plan">
        Bad-day plan
      </Link>
    </main>
  )
}
