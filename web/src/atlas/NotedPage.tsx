import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'

import TakeWith from '../ljos/TakeWith'

import { api, unwrap, type Job, type Noted, type NotedStatement } from '../api/client'
import { useItemChange } from '../map/useItemChange'
import { formatDate } from '../sources/labels'

const VERDICT_LABELS = { confirmed: 'You said this is right', wrong: 'You said this is not right' }
const ORIGIN_LABELS = { playback: 'in conversation', noted: 'here' }

/**
 * What Ljós noted: everything a conversation with him put in the atlas, newest first, and
 * what he noticed that is not there yet. Nothing he keeps about the owner is hidden.
 */
export default function NotedPage() {
  const [noted, setNoted] = useState<Noted | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const [busy, setBusy] = useState<string | null>(null)
  const [correcting, setCorrecting] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const change = useItemChange()

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/noted')
      .then((result) => !cancelled && setNoted(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  async function review(statement: NotedStatement, verdict: 'confirmed' | 'wrong' | 'removed', text?: string) {
    setBusy(statement.id)
    // A plain verdict is stored at once; a correction or a removal waits for the worker.
    const done: Job = { id: '', status: 'succeeded', error: null }
    const applied = await change.run(async () => {
      const result = unwrap(
        await api.POST('/api/v1/statements/{statement_id}/review', {
          params: { path: { statement_id: statement.id } },
          body: { verdict, text: text ?? null },
        }),
      )
      return result.job ?? done
    })
    setBusy(null)
    if (applied) {
      setCorrecting(null)
      setVersion((v) => v + 1)
    }
  }

  async function dismiss(noteId: string) {
    setBusy(noteId)
    try {
      unwrap(await api.POST('/api/v1/noted/notes/{note_id}/dismiss', { params: { path: { note_id: noteId } } }))
      setVersion((v) => v + 1)
    } catch {
      setFailed(true)
    } finally {
      setBusy(null)
    }
  }

  function submitCorrection(event: FormEvent, statement: NotedStatement) {
    event.preventDefault()
    const text = draft.trim()
    if (text) void review(statement, 'wrong', text)
  }

  const empty = noted !== null && noted.statements.length === 0 && noted.notes.length === 0
  return (
    <main className="page noted-page">
      <h1>What Ljós noted</h1>
      <p className="lede">
        Everything from your conversations with Ljós that is in your atlas, newest first. Say whether he has it right,
        put it in your own words, or remove it. Removed items can be restored from{' '}
        <Link to="/atlas/deleted">Deleted</Link>.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load what Ljós noted.
        </p>
      )}
      {change.error && (
        <p role="alert" className="error">
          {change.error.message}
        </p>
      )}
      {empty && <p className="muted">Ljós has not noted anything yet.</p>}

      {noted && noted.notes.length > 0 && (
        <section aria-labelledby="noted-waiting">
          <h2 id="noted-waiting">Noticed, not in your atlas yet</h2>
          <p className="muted">
            These wait until you have looked over the conversation in <Link to="/review">Review</Link>.
          </p>
          <ul className="deleted-list">
            {noted.notes.map((note) => (
              <li key={note.id} className="deleted-item noted-item">
                <div>
                  <p className="deleted-title">“{note.span}”</p>
                  <p>Ljós noted: {note.text}</p>
                  <p className="muted">
                    {formatDate(note.created_at)}
                    {note.played_back ? ' · he read this back to you' : ''}
                    {note.verdict ? ` · ${VERDICT_LABELS[note.verdict]}` : ''}
                  </p>
                </div>
                <button
                  type="button"
                  className="quiet small"
                  disabled={busy !== null}
                  onClick={() => dismiss(note.id)}
                  aria-label={`Dismiss the note on “${note.span}”`}
                >
                  Dismiss
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {noted && noted.statements.length > 0 && (
        <section aria-labelledby="noted-atlas">
          <h2 id="noted-atlas">In your atlas</h2>
          <ul className="deleted-list">
            {noted.statements.map((statement) => (
              <li key={statement.id} className="deleted-item noted-item">
                <div>
                  <p className="deleted-title">“{statement.quote}”</p>
                  <p>Understood as: {statement.text}</p>
                  {statement.note && <p>Ljós noted: {statement.note}</p>}
                  {statement.concepts.length > 0 && (
                    <p className="noted-concepts">
                      In your atlas under{' '}
                      {statement.concepts.map((concept, index) => (
                        <span key={concept.id}>
                          {index > 0 && ', '}
                          <Link to={`/atlas?node=${concept.id}`}>{concept.name}</Link>
                          {concept.is_hypothesis && ' (a guess)'}
                        </span>
                      ))}
                    </p>
                  )}
                  <p className="muted">
                    {formatDate(statement.said_at)}
                    {statement.verdict
                      ? ` · ${VERDICT_LABELS[statement.verdict]}, ${ORIGIN_LABELS[statement.verdict_origin ?? 'noted']}`
                      : ''}
                    {statement.conversation_id && (
                      <>
                        {' · '}
                        <Link to={`/talk/${statement.conversation_id}`}>The conversation</Link>
                      </>
                    )}
                  </p>
                  <TakeWith kind="statement" id={statement.id} name={`“${statement.quote}”`} called="this note" />
                  {correcting === statement.id && (
                    <form className="noted-correct" onSubmit={(event) => submitCorrection(event, statement)}>
                      <label htmlFor={`correct-${statement.id}`}>In your own words</label>
                      <textarea
                        id={`correct-${statement.id}`}
                        rows={2}
                        value={draft}
                        onChange={(event) => setDraft(event.target.value)}
                      />
                      <p className="muted">Your exact words above stay as you said them.</p>
                      <div className="noted-actions">
                        <button type="submit" disabled={busy !== null || !draft.trim()}>
                          Save correction
                        </button>
                        <button type="button" className="quiet small" onClick={() => setCorrecting(null)}>
                          Cancel
                        </button>
                      </div>
                    </form>
                  )}
                </div>
                <div className="noted-actions" role="group" aria-label={`For “${statement.quote}”`}>
                  <button
                    type="button"
                    className="quiet small"
                    disabled={busy !== null || statement.verdict === 'confirmed'}
                    onClick={() => review(statement, 'confirmed')}
                  >
                    That is right
                  </button>
                  <button
                    type="button"
                    className="quiet small"
                    disabled={busy !== null}
                    onClick={() => {
                      setDraft(statement.text)
                      setCorrecting(statement.id)
                    }}
                  >
                    Correct
                  </button>
                  <button
                    type="button"
                    className="quiet small"
                    disabled={busy !== null}
                    onClick={() => review(statement, 'removed')}
                  >
                    {busy === statement.id ? 'Working…' : 'Remove'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  )
}
