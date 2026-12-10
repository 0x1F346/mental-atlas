import { useCallback, useEffect, useState } from 'react'

import { api, unwrap, type Practice } from '../api/client'
import Library from './Library'

/**
 * Practices (plan v2 section 9.7): a few things to do, the owner's own links, and
 * what was noted afterwards. The page offers; it does not prescribe, and it keeps no
 * tally of what was done.
 */
export default function PracticesPage() {
  const [practices, setPractices] = useState<Practice[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/practices')
      .then((result) => {
        if (cancelled) return
        setPractices(unwrap(result).practices)
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  return (
    <main className="page therapy-page practices-page">
      <h1>Practices</h1>
      <p className="lede">A few plain things to do, and the ones you already use elsewhere. Take what helps and leave the rest.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load this page.
        </p>
      )}
      {practices && <Library practices={practices.filter((practice) => practice.status === 'ready')} onChange={refresh} />}
    </main>
  )
}
