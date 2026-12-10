import { useCallback, useEffect, useState } from 'react'

import { api, unwrap, type CopingTool, type Practice } from '../api/client'
import Drafts from './Drafts'
import Library from './Library'
import Player from './Player'

const POLL_MS = 2000

/**
 * Practices (plan v2 section 9.7): a few things to do, the owner's own links, and
 * what was noted afterwards. The page offers; it does not prescribe, and it keeps no
 * tally of what was done.
 */
export default function PracticesPage() {
  const [practices, setPractices] = useState<Practice[] | null>(null)
  const [tools, setTools] = useState<CopingTool[]>([])
  const [generating, setGenerating] = useState(false)
  const [outcome, setOutcome] = useState<'written' | 'refused' | 'nothing' | null>(null)
  const [failed, setFailed] = useState(false)
  // The practice a session is being held on, in place of the lists.
  const [active, setActive] = useState<Practice | null>(null)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    api
      .GET('/api/v1/practices')
      .then((result) => {
        if (cancelled) return
        const listed = unwrap(result)
        setPractices(listed.practices)
        setTools(listed.coping_tools ?? [])
        setGenerating(listed.generating ?? false)
        setOutcome(listed.last_generation ?? null)
        setFailed(false)
        // While a practice is being written, look again shortly.
        if (listed.generating) timer = setTimeout(refresh, POLL_MS)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [version, refresh])

  return (
    <main className="page therapy-page practices-page">
      <h1>Practices</h1>
      <p className="lede">A few plain things to do, and the ones you already use elsewhere. Take what helps and leave the rest.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load this page.
        </p>
      )}
      {active && (
        <Player
          practice={active}
          onClose={() => {
            setActive(null)
            refresh()
          }}
        />
      )}
      {practices && !active && (
        <>
          <Library
            practices={practices.filter((practice) => practice.status === 'ready')}
            tools={tools}
            onChange={refresh}
            onBegin={setActive}
          />
          <Drafts
            drafts={practices.filter((practice) => practice.status === 'draft')}
            generating={generating}
            outcome={outcome}
            onChange={refresh}
          />
        </>
      )}
    </main>
  )
}
