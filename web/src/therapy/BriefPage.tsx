import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, unwrap, type Brief, type InsightParagraph } from '../api/client'
import { inApp } from '../native/app'
import { printPage } from '../native/print'
import { transcriptLink } from '../sources/transcriptLink'
import { briefAsText, SECTION_TITLES, sectionsOf } from './brief'
import { formatDay, formatWhen } from './labels'

const POLL_MS = 1500
const ROLE_LABELS = { self: 'Me', therapist: 'Therapist', other: 'Other' } as const

/**
 * The brief for one session: what the atlas gives since the last one, and the owner's
 * own version of it once they have edited it. Printing it is how it becomes a PDF.
 */
export default function BriefPage() {
  const { appointmentId = '' } = useParams()
  const [brief, setBrief] = useState<Brief | null>(null)
  const [missing, setMissing] = useState(false)
  const [draft, setDraft] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  // The first build is asked for once, when the page finds none.
  const asked = useRef(false)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    async function load() {
      const query = { appointment_id: appointmentId }
      const result = await api.GET('/api/v1/therapy/brief', { params: { query } })
      if (cancelled) return
      if (!result.data) {
        setMissing(true)
        return
      }
      let found = result.data
      if (!found.built_at && !found.pending && !asked.current) {
        asked.current = true
        const queued = await api.POST('/api/v1/therapy/brief', { body: query })
        if (cancelled) return
        if (queued.data) found = queued.data
      }
      setBrief(found)
      if (found.pending) timer = setTimeout(load, POLL_MS)
    }
    load().catch(() => !cancelled && setError('Could not load the brief.'))
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [appointmentId, tick])

  async function send(action: () => Promise<Brief>) {
    setError(null)
    try {
      setBrief(await action())
      setTick((value) => value + 1)
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
      return false
    }
  }

  const body = { appointment_id: appointmentId }
  const buildAgain = () => send(async () => unwrap(await api.POST('/api/v1/therapy/brief', { body })))
  const saveText = (text: string | null) =>
    send(async () => unwrap(await api.PUT('/api/v1/therapy/brief', { body: { ...body, text } })))

  if (missing) {
    return (
      <main className="page therapy-page">
        <p>No such appointment.</p>
        <Link to="/therapy">Back to therapy</Link>
      </main>
    )
  }
  if (!brief) {
    return (
      <main className="page therapy-page" aria-busy={!error}>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </main>
    )
  }

  const when = formatWhen(brief.appointment.at)
  const paragraphs = brief.built?.paragraphs ?? []
  const heldBack = brief.built?.held_back ?? 0
  const notes = brief.appointment.notes_for_session
  const own = brief.text
  const editing = draft !== null

  function startEditing() {
    if (!brief) return
    setDraft(own ?? briefAsText(when, paragraphs, notes))
  }

  async function save() {
    if (draft === null) return
    if (await saveText(draft)) setDraft(null)
  }

  async function startAgain() {
    if (!window.confirm('Put your own version aside and show what the atlas gives?')) return
    await saveText(null)
  }

  return (
    <main className="page therapy-page brief-page">
      <p className="no-print">
        <Link to="/therapy">Back to therapy</Link>
      </p>
      <header className="brief-head">
        <p className="eyebrow">Brief for your session</p>
        <h1>{when}</h1>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {editing ? (
        <section className="stack no-print" aria-label="Edit the brief">
          <label>
            Your brief
            <textarea
              className="brief-editor"
              rows={22}
              value={draft}
              maxLength={20000}
              onChange={(event) => setDraft(event.target.value)}
            />
          </label>
          <p className="muted">This is yours to change. Only what is written here is printed.</p>
          <div className="row">
            <button type="button" onClick={save}>
              Save
            </button>
            <button type="button" className="quiet" onClick={() => setDraft(null)}>
              Cancel
            </button>
          </div>
        </section>
      ) : (
        <>
          <div className="row no-print brief-actions">
            <button type="button" onClick={() => void printPage('brief').catch(() => setError('Could not hand over the page.'))}>
              {inApp ? 'Print or share' : 'Print or save as PDF'}
            </button>
            <button type="button" className="quiet" onClick={startEditing}>
              Edit
            </button>
            {own !== null && own !== undefined && (
              <button type="button" className="quiet" onClick={startAgain}>
                Start again from the atlas
              </button>
            )}
          </div>
          {!inApp && <p className="muted no-print">To make a PDF, choose "Save as PDF" in the print window.</p>}

          {own !== null && own !== undefined ? (
            <section aria-label="Your brief" className="brief-own">
              <p className="muted no-print">
                Your own version{brief.edited_at ? `, saved ${formatDay(brief.edited_at.slice(0, 10))}` : ''}.
              </p>
              <div className="brief-text">{own}</div>
            </section>
          ) : (
            <section aria-label="The brief" aria-busy={brief.pending} className="brief-built">
              <BuiltBrief paragraphs={paragraphs} />
              {notes.trim() && (
                <section className="brief-section">
                  <h2>My notes for this session</h2>
                  <p className="brief-text">{notes}</p>
                </section>
              )}
              {brief.pending && <p role="status">The brief is being put together.</p>}
              {!brief.pending && paragraphs.length === 0 && !notes.trim() && (
                <p>The atlas has nothing new since the last session.</p>
              )}
            </section>
          )}

          <section className="no-print brief-foot stack">
            {heldBack > 0 && (
              <p className="muted" data-testid="brief-held-back">
                {heldBack === 1
                  ? '1 line is not shown, because something it rested on has been deleted.'
                  : `${heldBack} lines are not shown, because something they rested on has been deleted.`}
              </p>
            )}
            {own !== null && own !== undefined && paragraphs.length > 0 && (
              <details>
                <summary>What the atlas gives now</summary>
                <BuiltBrief paragraphs={paragraphs} />
              </details>
            )}
            {!brief.pending && (
              <div className="row">
                <button type="button" className="quiet" onClick={buildAgain}>
                  Build it again from the atlas
                </button>
                <span className="muted">
                  {brief.built_at ? `Built ${formatWhen(brief.built_at)}. ` : ''}
                  Building uses no AI model, and leaves your own version as it is.
                </span>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  )
}

function BuiltBrief({ paragraphs }: { paragraphs: InsightParagraph[] }) {
  return (
    <>
      {sectionsOf(paragraphs).map(([section, lines]) => (
        <section key={section} className="brief-section">
          <h2>{SECTION_TITLES[section] ?? section}</h2>
          <ul className="brief-lines">
            {lines.map((line, index) => (
              <li key={index}>
                <p>
                  {line.text}
                  {line.label === 'hypothesis' && <span className="tag hypothesis">Hypothesis</span>}
                  {line.label === 'observed' && <span className="tag">Observed</span>}
                </p>
                {line.cited
                  .filter((cited) => cited.kind === 'statement')
                  .map((cited) => (
                    <blockquote key={cited.id} className="brief-quote">
                      {cited.speaker_role && cited.speaker_role !== 'self' && (
                        <span className={`who speaker speaker-${cited.speaker_role}`}>
                          {ROLE_LABELS[cited.speaker_role]}
                        </span>
                      )}
                      <q>{cited.text}</q>
                      {cited.source_id && cited.segment_id && (
                        <Link
                          to={transcriptLink(cited.source_id, cited.segment_id, cited.id)}
                          className="to-transcript no-print"
                        >
                          Open in transcript
                        </Link>
                      )}
                    </blockquote>
                  ))}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  )
}
