import { Link } from 'react-router-dom'

import type { Greeting } from '../api/client'

/**
 * The return greeting: what he says, what it rests on, and after a long gap the choice
 * he offers. It never says how long the owner was away.
 */
export default function GreetingLine({ greeting, heading = false }: { greeting: Greeting; heading?: boolean }) {
  const cited = greeting.cited ?? []
  return (
    <div className="greeting">
      {heading ? <h1 className="home-greeting">{greeting.text}</h1> : <p className="greeting-text">{greeting.text}</p>}
      {cited.length > 0 && (
        <ul className="turn-cited" aria-label="What this rests on">
          {cited.map((item) => (
            <li key={`${item.kind}-${item.id}`}>
              {item.node_id ? (
                <Link to={`/atlas?node=${item.node_id}`} className="cited-chip">
                  {item.label}
                </Link>
              ) : (
                <span className="cited-chip">{item.label}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {greeting.choice && (
        <div className="greeting-choice" role="group" aria-label="How to begin">
          <Link to="/talk?opening=catch_up" className="button-link">
            Catch up
          </Link>
          <Link to="/talk?opening=pick_up" className="button-link">
            Pick up where we left off
          </Link>
        </div>
      )}
    </div>
  )
}
