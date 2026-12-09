import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Home } from '../api/client'
import GreetingLine from '../ljos/GreetingLine'
import Ljos from '../ljos/Ljos'
import { formatWhen, localToday } from '../therapy/labels'

// Shown when the home document cannot be read; otherwise the greeting comes with it.
const GREETING = 'Good to see you.'
// Shown to someone who has not met him yet. He introduces himself in the conversation.
const NOT_MET = 'Someone here would like to meet you.'

/** Home: Ljós in the middle, and under him at most four cards (plan v2 section 9.1). */
export default function HomePage() {
  const [home, setHome] = useState<Home | null>(null)

  useEffect(() => {
    let cancelled = false
    // When this device's day began, so "today's check-in" means the owner's today.
    const dayStart = new Date()
    dayStart.setHours(0, 0, 0, 0)
    api
      .GET('/api/v1/home', { params: { query: { day_start: dayStart.toISOString(), today: localToday() } } })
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
  const met = home?.ljos.met ?? true
  return (
    <main className="home">
      <Ljos state={home?.ljos.state ?? 'listening'} glow={home?.ljos.glow ?? 0.3} size={220} />
      {home?.greeting ? (
        <GreetingLine greeting={home.greeting} heading />
      ) : (
        <h1 className="home-greeting">{met ? GREETING : NOT_MET}</h1>
      )}
      {!home?.greeting?.choice && (
        <Link to="/talk" className="button-link home-talk">
          {met ? 'Talk with Ljós' : 'Meet Ljós'}
        </Link>
      )}
      <ul className="home-cards" aria-label="For today">
        {cards.map((card, index) => (
          <li key={`${card.kind}:${index}`}>
            <Link to={card.href} className="home-card">
              <span className="home-card-title">{card.title}</span>
              {card.at && <span className="home-card-detail">{formatWhen(card.at)}</span>}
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
