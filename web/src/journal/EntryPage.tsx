import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, unwrap, type JournalEntry } from '../api/client'
import { formatLongDate } from '../sources/labels'
import { dateInputValue, entryState, isResting, WAY_LABELS } from './labels'
import { useAutosave, type SaveState } from './useAutosave'

const SAVE_WORDS: Record<SaveState, string> = {
  saved: 'Saved',
  waiting: 'Saving…',
  saving: 'Saving…',
  failed: 'Not saved yet. It will be tried again.',
}

type Draft = { body?: string; title?: string; occurred_at?: string }

/** One journal entry: the editor while it is a draft, the entry itself afterwards. */
export default function EntryPage() {
  const { entryId = '' } = useParams()
  const [entry, setEntry] = useState<JournalEntry | null>(null)
  const [missing, setMissing] = useState(false)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    async function load() {
      try {
        const loaded = unwrap(await api.GET('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entryId } } }))
        if (cancelled) return
        setEntry(loaded)
        // A finished entry is followed until its source comes to rest.
        if (!isResting(loaded)) timer = setTimeout(load, 2000)
      } catch {
        if (!cancelled) setMissing(true)
      }
    }
    void load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
    // Loaded again when the entry is sent, to follow its source.
  }, [entryId, entry?.source_id])

  if (missing) {
    return (
      <main className="journal-page">
        <p role="alert" className="error">
          This entry could not be found.
        </p>
        <Link to="/journal">Back to the journal</Link>
      </main>
    )
  }
  if (!entry) return <main className="journal-page" aria-busy="true" />
  return (
    <main className="journal-page">
      <p className="journal-back">
        <Link to="/journal">Journal</Link>
      </p>
      {entry.source_id ? <Finished entry={entry} /> : <Editor key={entry.id} entry={entry} onChange={setEntry} />}
    </main>
  )
}

function Editor({ entry, onChange }: { entry: JournalEntry; onChange: (entry: JournalEntry) => void }) {
  const navigate = useNavigate()
  const [body, setBody] = useState(entry.body)
  const [title, setTitle] = useState(entry.title ?? '')
  const [date, setDate] = useState(() => dateInputValue(entry.occurred_at))
  const [busy, setBusy] = useState(false)
  const [discarding, setDiscarding] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = useCallback(
    async (draft: Draft) => {
      unwrap(await api.PUT('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } }, body: draft }))
    },
    [entry.id],
  )
  const { state, change, flush, drop } = useAutosave<Draft>(save)

  function edit(next: { body?: string; title?: string; date?: string }) {
    const now = { body, title, date, ...next }
    setBody(now.body)
    setTitle(now.title)
    setDate(now.date)
    setError(null)
    // The date goes only when the owner has changed it, so the time of day is kept otherwise.
    const dated = now.date && now.date !== dateInputValue(entry.occurred_at)
    change({
      body: now.body,
      title: now.title,
      ...(dated ? { occurred_at: new Date(`${now.date}T12:00:00`).toISOString() } : {}),
    })
  }

  async function done() {
    setBusy(true)
    setError(null)
    try {
      if (!(await flush())) throw new Error('unsaved')
      onChange(
        unwrap(await api.POST('/api/v1/journal/{entry_id}/finish', { params: { path: { entry_id: entry.id } } })),
      )
    } catch {
      setError('That did not go through. Your words are still here; try again in a moment.')
      setBusy(false)
    }
  }

  async function discard() {
    setBusy(true)
    drop()
    try {
      unwrap(await api.DELETE('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } } }))
      navigate('/journal')
    } catch {
      setError('The draft could not be discarded.')
      setBusy(false)
    }
  }

  return (
    <form
      className="journal-editor"
      aria-label="Journal entry"
      onSubmit={(event) => {
        event.preventDefault()
        void done()
      }}
    >
      <div className="journal-editor-head">
        <label className="journal-title">
          <span className="visually-hidden">Title (optional)</span>
          <input
            value={title}
            onChange={(event) => edit({ title: event.target.value })}
            maxLength={200}
            placeholder="Title (optional)"
          />
        </label>
        <label className="journal-date">
          <span className="visually-hidden">The day it is about</span>
          <input type="date" value={date} onChange={(event) => edit({ date: event.target.value })} required />
        </label>
      </div>
      {entry.prompt && <AskedBy prompt={entry.prompt} />}
      <label className="journal-body">
        <span className="visually-hidden">Your entry</span>
        <textarea
          value={body}
          onChange={(event) => edit({ body: event.target.value })}
          rows={14}
          placeholder="Write whatever is here."
          autoFocus
        />
      </label>
      <p className="journal-save" role="status">
        {SAVE_WORDS[state]}
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="journal-actions">
        <button type="submit" disabled={busy || !body.trim()}>
          Done
        </button>
        {discarding ? (
          <span className="journal-discard">
            Discard this draft?
            <button type="button" className="quiet small" onClick={discard} disabled={busy}>
              Yes, discard
            </button>
            <button type="button" className="quiet small" onClick={() => setDiscarding(false)}>
              Keep it
            </button>
          </span>
        ) : (
          <button type="button" className="quiet" onClick={() => setDiscarding(true)} disabled={busy}>
            Discard
          </button>
        )}
      </div>
      <p className="journal-hint">
        It is kept as you write. Done sends it to be read for the atlas; after that it cannot be changed here.
      </p>
    </form>
  )
}

function Finished({ entry }: { entry: JournalEntry }) {
  const state = entryState(entry)
  return (
    <article className="journal-entry">
      <header>
        <h1>{entry.title || formatLongDate(entry.occurred_at)}</h1>
        <p className="journal-entry-meta">
          {entry.title ? `${formatLongDate(entry.occurred_at)} · ` : ''}
          {WAY_LABELS[entry.way]}
        </p>
      </header>
      <p className="journal-entry-state" role="status">
        {entry.source_status === 'needs_review' ? (
          <Link to={`/review/${entry.source_id}`}>{state}</Link>
        ) : (
          state
        )}
        {' · '}
        <Link to={`/sources/${entry.source_id}`}>Open in Sources</Link>
      </p>
      {entry.prompt && <AskedBy prompt={entry.prompt} />}
      {entry.body && <div className="journal-entry-body">{entry.body}</div>}
    </article>
  )
}

/** The line Ljós offered, shown as his and apart from the entry: it is never part of it. */
function AskedBy({ prompt }: { prompt: string }) {
  return (
    <blockquote className="journal-asked">
      <span className="eyebrow">Ljós asked</span>
      {prompt}
    </blockquote>
  )
}
