import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Appointment, type Homework, type Source } from '../api/client'
import { Icon } from '../icons'
import ForTherapy from '../journeys/ForTherapy'
import { formatDate, formatTime, STATUS_LABELS } from '../sources/labels'
import Appointments from './Appointments'
import FlagList from './FlagList'
import HomeworkList from './HomeworkList'

interface Hub {
  appointments: Appointment[]
  homework: Homework[]
  sessions: Source[]
}

/** The therapy hub (plan v2 section 9.4): appointments, homework and the sessions themselves. */
export default function TherapyPage() {
  const [hub, setHub] = useState<Hub | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    Promise.all([api.GET('/api/v1/therapy/appointments'), api.GET('/api/v1/homework'), api.GET('/api/v1/sources')])
      .then(([appointments, homework, sources]) => {
        if (cancelled) return
        setHub({
          appointments: unwrap(appointments).appointments,
          homework: unwrap(homework).homework,
          sessions: unwrap(sources).filter((source) => source.kind === 'therapy_session'),
        })
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  return (
    <main className="page therapy-page">
      <h1>Therapy</h1>
      <p className="lede">What you bring to your sessions, and what you take from them.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load this page.
        </p>
      )}
      {hub && (
        <>
          <Appointments appointments={hub.appointments} sessions={hub.sessions} onChange={refresh} />
          <FlagList />
          <ForTherapy />
          <HomeworkList homework={hub.homework} onChange={refresh} />
          <section aria-labelledby="sessions-heading" className="therapy-section">
            <h2 id="sessions-heading">Sessions</h2>
            {hub.sessions.length === 0 && <p className="muted">No session has been added yet.</p>}
            <ul className="therapy-list" aria-label="Sessions">
              {hub.sessions.map((source) => (
                <li key={source.id} className="therapy-item therapy-session">
                  <Link to={`/sources/${source.id}`} className="therapy-session-title">
                    <Icon name="waveform" size={16} />
                    {source.title}
                  </Link>
                  <p className="muted">
                    {formatDate(source.occurred_at)}
                    {source.duration_ms ? ` · ${formatTime(source.duration_ms)}` : ''}
                    {source.status !== 'ready' ? ` · ${STATUS_LABELS[source.status]}` : ''}
                  </p>
                </li>
              ))}
            </ul>
            <Link to="/sources/new?kind=therapy_session" className="button-link">
              Add a session
            </Link>
          </section>
        </>
      )}
    </main>
  )
}
