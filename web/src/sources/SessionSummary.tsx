import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type InsightParagraph, type SummaryState } from '../api/client'
import BringToTherapy from '../therapy/BringToTherapy'
import { transcriptLink } from './transcriptLink'

const ROLE_LABELS = { self: 'Me', therapist: 'Therapist', other: 'Other' } as const
const POLL_MS = 2000

/**
 * The summary of a therapy session: written by a model from the statements the session
 * gave the atlas, each paragraph with the statements it rests on.
 */
export default function SessionSummary({ sourceId }: { sourceId: string }) {
  const [state, setState] = useState<SummaryState | null>(null)
  const [failed, setFailed] = useState(false)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    async function load() {
      const result = await api.GET('/api/v1/sources/{source_id}/summary', {
        params: { path: { source_id: sourceId } },
      })
      if (cancelled || !result.data) return
      setState(result.data)
      if (result.data.pending) timer = setTimeout(load, POLL_MS)
    }
    // A summary that cannot be read is not shown; the page around it still works.
    load().catch(() => undefined)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [sourceId, tick])

  async function write() {
    setFailed(false)
    try {
      setState(
        unwrap(await api.POST('/api/v1/sources/{source_id}/summary', { params: { path: { source_id: sourceId } } })),
      )
      setTick((value) => value + 1)
    } catch {
      setFailed(true)
    }
  }

  if (!state) return null
  const summary = state.summary
  const paragraphs = summary?.paragraphs ?? []
  const heldBack = summary?.held_back ?? 0
  return (
    <section className="card stack session-summary" aria-label="Summary of the session" aria-busy={state.pending}>
      <h2>Summary</h2>
      <p className="muted summary-note">
        Written by AI from the statements this session gave your atlas, and nothing else. Each paragraph shows what it
        rests on.
      </p>
      {paragraphs.map((paragraph, index) => (
        <SummaryParagraph key={index} paragraph={paragraph} insightId={summary?.id ?? ''} />
      ))}
      {heldBack > 0 && (
        <p className="muted" data-testid="summary-held-back">
          {heldBack === 1
            ? '1 paragraph is not shown, because something it rested on has been deleted.'
            : `${heldBack} paragraphs are not shown, because something they rested on has been deleted.`}
        </p>
      )}
      {!state.pending && paragraphs.length === 0 && heldBack === 0 && <p>There is no summary of this session yet.</p>}
      {state.pending ? (
        <p role="status">The summary is being written.</p>
      ) : (
        <div className="row">
          <button type="button" className="quiet" onClick={write}>
            {summary ? 'Write it again' : 'Write a summary'}
          </button>
          <span className="muted">A small paid run.</span>
        </div>
      )}
      {failed && (
        <p role="alert" className="error">
          The summary could not be asked for.
        </p>
      )}
    </section>
  )
}

function SummaryParagraph({ paragraph, insightId }: { paragraph: InsightParagraph; insightId: string }) {
  const count = paragraph.cited.length
  return (
    <div className="summary-paragraph">
      <p>{paragraph.text}</p>
      <details>
        <summary>{count === 1 ? 'Rests on 1 statement' : `Rests on ${count} statements`}</summary>
        <ul className="summary-cited">
          {paragraph.cited.map((cited) => (
            <li key={cited.id}>
              {cited.speaker_role && (
                <span className={`who speaker speaker-${cited.speaker_role}`}>{ROLE_LABELS[cited.speaker_role]}</span>
              )}
              <q>{cited.text}</q>
              {cited.source_id && cited.segment_id && (
                <Link to={transcriptLink(cited.source_id, cited.segment_id, cited.id)} className="to-transcript">
                  Open in transcript
                </Link>
              )}
            </li>
          ))}
        </ul>
      </details>
      {insightId && <BringToTherapy kind="insight" id={insightId} part={paragraph.index} name="this paragraph" />}
    </div>
  )
}
