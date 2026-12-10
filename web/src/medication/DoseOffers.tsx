import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type DoseOffer } from '../api/client'
import { localToday } from '../therapy/labels'
import { dayStart, OUTCOME_LABELS } from './labels'

interface Props {
  /** What the owner just wrote to Ljós. */
  said: string
}

/** Log an offered dose against the scheduled time of today nearest to now with nothing logged. */
async function logDose(offer: DoseOffer) {
  const day = localToday()
  const today = unwrap(await api.GET('/api/v1/intake/today', { params: { query: { day_start: dayStart(day), day } } }))
  const now = Date.now()
  const open = today.slots
    .filter((slot) => slot.regimen_id === offer.regimen_id && !slot.intake)
    .sort((a, b) => Math.abs(new Date(a.due_at).getTime() - now) - Math.abs(new Date(b.due_at).getTime() - now))[0]
  unwrap(await api.POST('/api/v1/intake', { body: { regimen_id: offer.regimen_id, outcome: offer.outcome, due_at: open?.due_at, note: '' } }))
}

/**
 * When the owner tells Ljós they took or skipped something on their list, offer to log it
 * (plan v2 section 9.6). Code reads the message against the list; no model is asked. Nothing
 * is written until the owner taps, and "No" writes nothing.
 */
export default function DoseOffers({ said }: Props) {
  const [offers, setOffers] = useState<DoseOffer[]>([])
  const [logged, setLogged] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .POST('/api/v1/intake/told', { body: { text: said } })
      .then((result) => !cancelled && setOffers(unwrap(result).offers))
      // Without an answer there is nothing to offer; the medication page is still there.
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [said])

  async function log(offer: DoseOffer) {
    setBusy(true)
    setFailed(false)
    try {
      await logDose(offer)
      setLogged((before) => [...before, offer.substance_name])
      setOffers((before) => before.filter((other) => other.regimen_id !== offer.regimen_id))
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  if (offers.length === 0 && logged.length === 0) return null
  return (
    <div className="dose-offers">
      {offers.length > 0 && (
        <ul aria-label="Log a dose" className="dose-offer-list">
          {offers.map((offer) => (
            <li key={offer.regimen_id} className="dose-offer">
              <span>
                Log it? {offer.substance_name}, {offer.dose_text}: {OUTCOME_LABELS[offer.outcome].toLowerCase()}
              </span>
              <span className="row">
                <button type="button" className="small" disabled={busy} onClick={() => log(offer)} aria-label={`Log ${offer.substance_name} as ${OUTCOME_LABELS[offer.outcome].toLowerCase()}`}>
                  Log it
                </button>
                <button
                  type="button"
                  className="quiet small"
                  disabled={busy}
                  aria-label={`Do not log ${offer.substance_name}`}
                  onClick={() => setOffers((before) => before.filter((other) => other.regimen_id !== offer.regimen_id))}
                >
                  No
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {failed && (
        <p role="alert" className="error">
          That was not logged. You can log it on the <Link to="/medication">medication page</Link>.
        </p>
      )}
      {logged.length > 0 && (
        <p className="talk-checked-in" role="status">
          Logged: {logged.join(', ')}. <Link to="/medication">Medication</Link>
        </p>
      )}
    </div>
  )
}
