import { useCallback, useEffect, useState } from 'react'

import { api, unwrap, type SignalSeries } from '../api/client'
import Charts from './Charts'
import Entry from './Entry'
import Imports from './Imports'
import SeriesList from './SeriesList'

/**
 * Body signals (plan v2 section 9.6): measures the owner enters or brings in from a
 * file of their own. The page shows what was recorded and draws no conclusion from it.
 */
export default function SignalsPage() {
  const [series, setSeries] = useState<SignalSeries[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/signals')
      .then((result) => {
        if (cancelled) return
        setSeries(unwrap(result).series)
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  return (
    <main className="page therapy-page signals-page">
      <h1>Body signals</h1>
      <p className="lede">Sleep, steps, heart rate and anything else you measure. Entered by you, or read from a file of yours.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load this page.
        </p>
      )}
      {series && (
        <>
          <Charts series={series} version={version} />
          <Entry series={series} version={version} onChange={refresh} />
          <SeriesList series={series} onChange={refresh} />
          <Imports onChange={refresh} />
        </>
      )}
    </main>
  )
}
