import { useCallback, useEffect, useState } from 'react'

import { api, unwrap, type IntakeDay } from '../api/client'
import { formatDay, localToday } from '../therapy/labels'
import { dayStart, OUTCOME_LABELS, OUTCOMES, shiftDay, type Outcome } from './labels'

interface Props {
  /** Changes when a regimen was added, changed or removed, so the list is read again. */
  version: number
}

const clock = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

/**
 * What is due on one day, with taken, skipped and late (plan v2 section 9.6). A dose with
 * nothing logged shows nothing: the list never says that one was missed. Any day can be
 * opened, so that an earlier day can be filled in.
 */
export default function TodayList({ version }: Props) {
  const today = localToday()
  const [day, setDay] = useState(today)
  const [list, setList] = useState<IntakeDay | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [reads, setReads] = useState(0)
  const reload = useCallback(() => setReads((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/intake/today', { params: { query: { day_start: dayStart(day), day } } })
      .then((result) => {
        if (cancelled) return
        setList(unwrap(result))
        setError(null)
      })
      .catch(() => !cancelled && setError('Could not load the list.'))
    return () => {
      cancelled = true
    }
  }, [day, version, reads])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      reload()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
    } finally {
      setBusy(false)
    }
  }

  const log = (regimenId: string, outcome: Outcome, dueAt?: string) =>
    run(async () => unwrap(await api.POST('/api/v1/intake', { body: { regimen_id: regimenId, outcome, due_at: dueAt, note: '' } })))

  const takeBack = (intakeId: string) =>
    run(async () => {
      const result = await api.DELETE('/api/v1/intake/{intake_id}', { params: { path: { intake_id: intakeId } } })
      if (!result.response.ok) throw new Error('Could not take it back.')
    })

  const shown = list && list.day === day ? list : null
  const nothing = shown && shown.slots.length === 0 && shown.as_needed.length === 0

  return (
    <section aria-labelledby="today-heading" className="therapy-section">
      <h2 id="today-heading">{day === today ? 'Today' : formatDay(day)}</h2>
      <div className="row med-days">
        <button type="button" className="quiet small" onClick={() => setDay(shiftDay(day, -1))}>
          Day before
        </button>
        <button type="button" className="quiet small" onClick={() => setDay(shiftDay(day, 1))}>
          Day after
        </button>
        {day !== today && (
          <button type="button" className="quiet small" onClick={() => setDay(today)}>
            Today
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {nothing && <p className="muted">Nothing is scheduled for this day.</p>}
      {shown && shown.slots.length > 0 && (
        <ul className="therapy-list" aria-label="Scheduled">
          {shown.slots.map((slot) => (
            <li key={`${slot.regimen_id}:${slot.time}`} className="therapy-item med-slot">
              <p className="med-what">
                <span className="med-time">{slot.time}</span> <span className="med-name">{slot.substance_name}</span>{' '}
                <span className="med-dose">{slot.dose_text}</span>
              </p>
              <div className="row med-outcomes" role="group" aria-label={`${slot.substance_name} at ${slot.time}`}>
                {OUTCOMES.map((outcome) => {
                  const pressed = slot.intake?.outcome === outcome
                  return (
                    <button
                      key={outcome}
                      type="button"
                      className={pressed ? 'med-outcome pressed' : 'med-outcome quiet'}
                      aria-pressed={pressed}
                      disabled={busy}
                      onClick={() => (pressed && slot.intake ? takeBack(slot.intake.id) : log(slot.regimen_id, outcome, slot.due_at))}
                    >
                      {OUTCOME_LABELS[outcome]}
                    </button>
                  )
                })}
              </div>
            </li>
          ))}
        </ul>
      )}
      {shown && shown.as_needed.length > 0 && (
        <>
          <h3 className="therapy-sub">Without a set time</h3>
          <ul className="therapy-list" aria-label="Without a set time">
            {shown.as_needed.map((entry) => (
              <li key={entry.regimen_id} className="therapy-item med-slot">
                <p className="med-what">
                  <span className="med-name">{entry.substance_name}</span> <span className="med-dose">{entry.dose_text}</span>
                </p>
                {entry.intakes.length > 0 && (
                  <ul className="med-logged" aria-label={`${entry.substance_name}, logged`}>
                    {entry.intakes.map((intake) => (
                      <li key={intake.id}>
                        {OUTCOME_LABELS[intake.outcome]} at {clock.format(new Date(intake.at))}{' '}
                        <button type="button" className="linklike muted" disabled={busy} onClick={() => takeBack(intake.id)}>
                          Take it back
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {day === today && (
                  <button type="button" className="quiet small" disabled={busy} onClick={() => log(entry.regimen_id, 'taken')}>
                    Took it now
                  </button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
