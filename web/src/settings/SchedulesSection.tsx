import { useEffect, useState } from 'react'

import { api, unwrap, type Schedule } from '../api/client'

const LABELS: Record<Schedule['job_kind'], string> = {
  weekly_review: 'A review of the week',
  monthly_review: 'A review of the month',
  backup: 'A backup of the database on this machine',
}
const WHEN = new Intl.DateTimeFormat(undefined, {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  hour: 'numeric',
  minute: '2-digit',
})

/** What is done at set times, and whether each is on. Nothing here sends anything. */
export default function SchedulesSection() {
  const [schedules, setSchedules] = useState<Schedule[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/schedules')
      .then((result) => !cancelled && setSchedules(unwrap(result).schedules))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  async function turn(kind: Schedule['job_kind'], enabled: boolean) {
    setFailed(false)
    try {
      const changed = unwrap(
        await api.PATCH('/api/v1/schedules/{job_kind}', {
          params: { path: { job_kind: kind } },
          body: { enabled },
        }),
      )
      setSchedules((current) => (current ?? []).map((row) => (row.job_kind === kind ? changed : row)))
    } catch {
      setFailed(true)
    }
  }

  return (
    <section aria-labelledby="schedules-heading" className="settings-section">
      <h2 id="schedules-heading">Done at set times</h2>
      <p className="muted">
        A review is built from your atlas and waits in Reviews until you open it. Nothing is sent to you or to anyone. A
        time missed while the app was not running is made up once, the next time it runs.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load or save this.
        </p>
      )}
      <ul className="settings-list">
        {(schedules ?? []).map((row) => (
          <li key={row.job_kind}>
            <label className="inline">
              <input
                type="checkbox"
                checked={row.enabled}
                onChange={(event) => turn(row.job_kind, event.target.checked)}
              />
              {LABELS[row.job_kind]}
            </label>
            {row.enabled && <span className="muted"> Next: {WHEN.format(new Date(row.next_run_at))}</span>}
          </li>
        ))}
      </ul>
    </section>
  )
}
