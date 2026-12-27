import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, fileUrl, unwrap, type JournalEntry } from '../api/client'
import Dialog from '../shell/Dialog'
import { useLeaveGuard } from '../shell/leaving'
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
// Browsers finish a keepalive request only while such requests hold under 64 KiB in all.
const KEEPALIVE_BYTES = 60_000

/** One journal entry: the editor while it is a draft, the entry itself afterwards. */
export default function EntryPage() {
  const { entryId = '' } = useParams()
  const [entry, setEntry] = useState<JournalEntry | null>(null)
  const [missing, setMissing] = useState(false)
  const reading = entry?.page_status === 'reading'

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
    // Loaded again when the entry is sent, to follow its source, and when a page is
    // sent to be read, to follow the reading.
  }, [entryId, entry?.source_id, reading])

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
      {entry.source_id ? (
        <Finished entry={entry} />
      ) : entry.page_status === 'waiting' || entry.page_status === 'reading' ? (
        <PagePending entry={entry} />
      ) : (
        <Editor key={entry.id} entry={entry} onChange={setEntry} />
      )}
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
  const unread = entry.page_status === 'failed'
  const redated = useRef(false)

  // Left with nothing in it, an entry is not kept; left with new words, the owner is asked (D-174).
  const [leave, setLeave] = useState<(() => void) | null>(null)
  const empty = !body.trim() && !title.trim() && !entry.page_url
  const written = body !== entry.body || title !== (entry.title ?? '')
  const gone = useRef(false)
  useLeaveGuard((go) => {
    if (busy || leave) return
    // One that is empty is put away as the editor goes, whichever way it is left.
    if (empty || !written) go()
    else setLeave(() => go)
  })
  const unkept = useRef(false)
  useEffect(() => {
    unkept.current = empty
  }, [empty])
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      // A moment later, for an editor that is only being put up again has not been left.
      setTimeout(() => {
        if (mounted.current || gone.current || !unkept.current) return
        void api.DELETE('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } } }).catch(() => undefined)
      })
    }
  }, [entry.id])

  async function keepDraft() {
    setBusy(true)
    if (await flush()) return leave?.()
    setLeave(null)
    setBusy(false)
    setError('That could not be saved. Your words are still here; try again in a moment.')
  }

  async function readAgain() {
    setBusy(true)
    setError(null)
    try {
      if (!(await flush())) throw new Error('unsaved')
      onChange(unwrap(await api.POST('/api/v1/journal/{entry_id}/read', { params: { path: { entry_id: entry.id } } })))
    } catch {
      setError('The page could not be sent to be read again.')
      setBusy(false)
    }
  }

  const save = useCallback(
    async (draft: Draft, leaving: boolean) => {
      // A plain request may be dropped when the page goes; one marked keepalive is
      // finished by the browser, which takes such a request only when it is small.
      const keepalive = leaving && new Blob([JSON.stringify(draft)]).size <= KEEPALIVE_BYTES
      unwrap(
        await api.PUT('/api/v1/journal/{entry_id}', {
          params: { path: { entry_id: entry.id } },
          body: draft,
          keepalive,
        }),
      )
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
    // The date goes only when the owner has changed it, so the time of day is kept
    // otherwise. Once changed it goes with every save, or a change back to the first
    // date would look like no change and the server would keep the one in between.
    if (now.date && now.date !== dateInputValue(entry.occurred_at)) redated.current = true
    const dated = now.date && redated.current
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

  async function discard(then: () => void = () => navigate('/journal')) {
    setBusy(true)
    drop()
    try {
      unwrap(await api.DELETE('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } } }))
      gone.current = true
      then()
    } catch {
      setLeave(null)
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
      {entry.page_url && <PageImage url={entry.page_url} />}
      {entry.page_status === 'read' && (
        <p className="journal-check">
          This is what was read from your page. Check it against the picture and correct anything that is wrong
          before you send it. A word that could not be made out is marked [?].
        </p>
      )}
      {unread && (
        <p className="journal-check" role="status">
          The page could not be read. You can type it here, or{' '}
          <button type="button" className="quiet small" onClick={readAgain} disabled={busy}>
            try reading it again
          </button>
        </p>
      )}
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
            <button type="button" className="quiet small" onClick={() => discard()} disabled={busy}>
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
      {leave && (
        <Dialog
          title="Keep this entry as a draft?"
          onCancel={() => setLeave(null)}
          actions={
            <>
              <button type="button" className="danger" onClick={() => discard(leave)} disabled={busy}>
                Discard
              </button>
              <button type="button" className="quiet" onClick={() => setLeave(null)} disabled={busy}>
                Keep writing
              </button>
              <button type="button" data-first onClick={keepDraft} disabled={busy}>
                Save draft
              </button>
            </>
          }
        >
          <p>You have not sent it to your atlas yet. A draft waits in your journal until you come back to it.</p>
        </Dialog>
      )}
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
      {entry.page_url && <PageImage url={entry.page_url} />}
    </article>
  )
}

/** A photographed page while its image is on its way or being read. */
function PagePending({ entry }: { entry: JournalEntry }) {
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)

  async function discard() {
    try {
      unwrap(await api.DELETE('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } } }))
      navigate('/journal')
    } catch {
      setError('The page could not be discarded.')
    }
  }

  return (
    <section className="journal-pending" aria-label="Photographed page">
      {entry.page_url && <PageImage url={entry.page_url} />}
      <p role="status">
        {entry.page_status === 'reading'
          ? 'Reading the page… You will check the text before anything is sent.'
          : 'The picture did not arrive. Discard this and try again.'}
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="journal-actions">
        <button type="button" className="quiet" onClick={discard}>
          Discard
        </button>
      </div>
    </section>
  )
}

/** The owner's own page. Its link is short-lived, so the first one is kept while the page is open. */
function PageImage({ url }: { url: string }) {
  const [kept] = useState(url)
  return (
    <figure className="journal-page-image">
      <img src={fileUrl(kept)} alt="The page you photographed" />
    </figure>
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
