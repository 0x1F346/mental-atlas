import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type LabResult, type Regimen, type Substance } from '../api/client'
import Labs from './Labs'
import Regimens from './Regimens'
import TodayList from './TodayList'

interface Lists {
  substances: Substance[]
  regimens: Regimen[]
  labs: LabResult[]
}

/**
 * Medication and supplements (plan v2 section 9.6): what is due today, what the owner
 * takes, and lab results. The app keeps what is typed and gives no advice.
 */
export default function MedicationPage() {
  const [lists, setLists] = useState<Lists | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    Promise.all([api.GET('/api/v1/substances'), api.GET('/api/v1/regimens'), api.GET('/api/v1/labs')])
      .then(([substances, regimens, labs]) => {
        if (cancelled) return
        setLists({
          substances: unwrap(substances).substances,
          regimens: unwrap(regimens).regimens,
          labs: unwrap(labs).results,
        })
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  return (
    <main className="page therapy-page medication-page">
      <h1>Medication</h1>
      <p className="lede">What you take, and what you logged. Questions about a dose are for your prescriber or pharmacist.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load this page.
        </p>
      )}
      <TodayList version={version} />
      {lists && (
        <>
          <Regimens substances={lists.substances} regimens={lists.regimens} onChange={refresh} />
          <Labs results={lists.labs} onChange={refresh} />
          <section aria-labelledby="prescriber-heading" className="therapy-section">
            <h2 id="prescriber-heading">For your prescriber</h2>
            <p className="muted">What you take, what you logged and your check-ins over a period, to print and take along.</p>
            <Link to="/medication/history" className="button-link">
              Open the history
            </Link>
          </section>
        </>
      )}
    </main>
  )
}
