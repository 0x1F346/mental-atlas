import { useState } from 'react'
import { Link } from 'react-router-dom'

import type { CheckIn } from '../api/client'
import CheckInForm from './CheckInForm'
import MoodChart from './MoodChart'

/** The check-in on its own page, reached from home. */
export default function CheckInPage() {
  const [saved, setSaved] = useState<CheckIn | null>(null)
  // Counts saves on this page, only so the chart reads again after one.
  const [saves, setSaves] = useState(0)
  return (
    <main className="checkin-page">
      <h1>How are you today?</h1>
      {saved ? (
        <div className="checkin-saved" role="status">
          <p>Saved.</p>
          {saved.note_source_id && (
            <p>
              Your note is being read. <Link to="/review">It will wait for you in Review</Link>.
            </p>
          )}
          <p className="checkin-next">
            <Link to="/">Home</Link>
            <Link to="/talk">Talk with Ljós</Link>
            <button type="button" className="linklike" onClick={() => setSaved(null)}>
              Check in again
            </button>
          </p>
        </div>
      ) : (
        <CheckInForm
          onSaved={(checkIn) => {
            setSaved(checkIn)
            setSaves((before) => before + 1)
          }}
        />
      )}
      <MoodChart refresh={saves} />
    </main>
  )
}
