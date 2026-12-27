import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type MedicationHistory } from '../api/client'
import { inApp } from '../native/app'
import { printPage } from '../native/print'
import { formatDay, formatWhen, localToday } from '../therapy/labels'
import { KIND_LABELS, periodLine, scheduleLine, shiftDay } from './labels'

/**
 * The history for a prescriber (plan v2 section 9.6): regimens, what was logged and the
 * check-ins of a period the owner chooses. Printing it is how it becomes paper or a PDF.
 * It shows counts as logged and draws no conclusion from them.
 */
export default function ExportPage() {
  const [to, setTo] = useState(localToday())
  const [from, setFrom] = useState(shiftDay(localToday(), -29))
  const [history, setHistory] = useState<MedicationHistory | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    if (!from || !to) return
    api
      .GET('/api/v1/medication/export', {
        params: { query: { period_from: from, period_to: to, utc_offset_minutes: -new Date().getTimezoneOffset() } },
      })
      .then((result) => {
        if (cancelled) return
        setHistory(unwrap(result))
        setError(null)
      })
      .catch((failure: unknown) => {
        if (cancelled) return
        setHistory(null)
        setError(failure instanceof Error ? failure.message : 'Could not load the history.')
      })
    return () => {
      cancelled = true
    }
  }, [from, to])

  return (
    <main className="page brief-page med-export">
      <p className="no-print">
        <Link to="/medication">Back to medication</Link>
      </p>
      <h1>Medication history</h1>
      <div className="row no-print med-period">
        <label>
          From
          <input type="date" value={from} max={to} onChange={(event) => setFrom(event.target.value)} required />
        </label>
        <label>
          To
          <input type="date" value={to} min={from} onChange={(event) => setTo(event.target.value)} required />
        </label>
        <button type="button" onClick={() => void printPage('medication').catch(() => setError('Could not hand over the page.'))} disabled={!history}>
          {inApp ? 'Print or share' : 'Print or save as PDF'}
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {history && (
        <>
          <p className="lede">
            {formatDay(history.period_from)} to {formatDay(history.period_to)}
          </p>
          <p className="muted">
            Doses are written as I typed them. The counts are what I logged in the app. A dose with nothing logged may have been taken.
          </p>
          <section aria-labelledby="export-regimens" className="brief-section">
            <h2 id="export-regimens">What I take</h2>
            {history.regimens.length === 0 && <p className="muted">Nothing was on the list in this period.</p>}
            <ul className="therapy-list" aria-label="Regimens in this period">
              {history.regimens.map((row, index) => (
                <li key={index} className="therapy-item">
                  <p className="med-what">
                    <span className="med-name">{row.substance_name}</span> <span className="med-dose">{row.dose_text}</span>
                  </p>
                  <p>
                    {KIND_LABELS[row.substance_kind]}
                    {row.form ? `, ${row.form}` : ''} · {scheduleLine(row.schedule)} · {periodLine(row)}
                  </p>
                  {row.reason_text && <p>For: {row.reason_text}</p>}
                  {row.prescriber && <p>Prescribed by {row.prescriber}</p>}
                  <dl className="med-counts">
                    {row.scheduled > 0 && (
                      <>
                        <dt>Scheduled in this period</dt>
                        <dd>{row.scheduled}</dd>
                      </>
                    )}
                    <dt>Logged as taken</dt>
                    <dd>{row.taken}</dd>
                    <dt>Logged as late</dt>
                    <dd>{row.late}</dd>
                    <dt>Logged as skipped</dt>
                    <dd>{row.skipped}</dd>
                    {row.scheduled > 0 && (
                      <>
                        <dt>Nothing logged</dt>
                        <dd>{row.nothing_logged}</dd>
                      </>
                    )}
                  </dl>
                </li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="export-check-ins" className="brief-section">
            <h2 id="export-check-ins">Check-ins</h2>
            {history.check_ins.length === 0 ? (
              <p className="muted">No check-in in this period.</p>
            ) : (
              <div className="table-scroll">
                <table className="med-table">
                  <caption className="visually-hidden">Check-ins in this period, oldest first. Mood, energy and sleep quality run from 1 to 5.</caption>
                  <thead>
                    <tr>
                      <th scope="col">When</th>
                      <th scope="col">Mood (1 to 5)</th>
                      <th scope="col">Energy (1 to 5)</th>
                      <th scope="col">Sleep, hours</th>
                      <th scope="col">Sleep quality (1 to 5)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.check_ins.map((row) => (
                      <tr key={row.at}>
                        <th scope="row">{formatWhen(row.at)}</th>
                        <td>{row.mood}</td>
                        <td>{row.energy}</td>
                        <td>{row.sleep_hours ?? ''}</td>
                        <td>{row.sleep_quality ?? ''}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  )
}
