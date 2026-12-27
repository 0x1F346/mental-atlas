import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { CONTACT_SECTIONS, fill, readPlan, type FullPlan } from './plan'
import Reach from './Reach'

/**
 * The owner's own contacts, read from the bad-day plan as it is now and shown under a
 * crisis reply. Nothing here is written by a model, and no number is supplied by the app.
 */
export default function PlanContacts() {
  const [plan, setPlan] = useState<FullPlan | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    readPlan()
      .then((found) => {
        if (!cancelled) setPlan(fill(found.sections))
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const sections = CONTACT_SECTIONS.map((section) => ({ ...section, rows: plan?.[section.key] ?? [] })).filter(
    (section) => section.rows.length > 0,
  )
  return (
    <aside className="plan-contacts" aria-label="People and lines you wrote down">
      {sections.map((section) => (
        <section key={section.key}>
          <h3>{section.title}</h3>
          <ul>
            {section.rows.map((row, index) => (
              <li key={index}>
                <span className="plan-contact-name">{row.name}</span>
                {row.how_to_reach && (
                  <span className="plan-contact-reach">
                    <Reach text={row.how_to_reach} name={row.name} />
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
      {(plan || failed) && sections.length === 0 && (
        <p>
          {failed
            ? 'Your plan could not be read just now.'
            : 'You have not written down any people or lines yet.'}{' '}
          If you are in immediate danger, call your local emergency number.
        </p>
      )}
      <Link to="/plan">Open your bad-day plan</Link>
    </aside>
  )
}
