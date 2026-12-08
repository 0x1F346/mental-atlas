import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { api, ApiFailure, unwrap, type JournalEntrySummary, type JournalPrompt } from '../api/client'
import { Icon } from '../icons'
import Ljos from '../ljos/Ljos'
import { formatDate } from '../sources/labels'
import { useFileDrop } from '../sources/useFileDrop'
import { entryState, isResting, WAY_ICONS, WAY_LABELS } from './labels'
import FilePicker from './FilePicker'
import { ACCEPTED, addFile, FileRefused } from './files'
import Recorder from './Recorder'

/** The journal: ways to add an entry, and every entry, newest first (plan v2 section 9.3). */
export default function JournalPage() {
  const navigate = useNavigate()
  const [entries, setEntries] = useState<JournalEntrySummary[] | null>(null)
  const [prompt, setPrompt] = useState<JournalPrompt | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Keep asking while an entry is still on its way to the atlas.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    let cancelled = false
    async function load() {
      try {
        const journal = unwrap(await api.GET('/api/v1/journal'))
        const listed = journal.entries
        if (cancelled) return
        setEntries(listed)
        setPrompt(journal.prompt ?? null)
        setError(null)
        if (listed.some((entry) => !isResting(entry))) timer = setTimeout(load, 2000)
      } catch {
        if (!cancelled) setError('The journal could not be loaded.')
      }
    }
    void load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [])

  async function write(way: 'written' | 'guided' = 'written') {
    setBusy(true)
    setError(null)
    try {
      const entry = unwrap(await api.POST('/api/v1/journal', { body: { way, body: '' } }))
      navigate(`/journal/${entry.id}`)
    } catch {
      setError('A new entry could not be started.')
      setBusy(false)
    }
  }

  async function add(file: File) {
    setBusy(true)
    setError(null)
    try {
      navigate(`/journal/${await addFile(file)}`)
    } catch (failure) {
      // Only words written for the owner are shown; anything else gets a plain line.
      const known = failure instanceof FileRefused || failure instanceof ApiFailure
      setError(known ? failure.message : 'That could not be added. Try again in a moment.')
      setBusy(false)
    }
  }

  const drop = useFileDrop(add, busy)
  const drafts = entries?.filter((entry) => !entry.source_id) ?? []
  const sent = entries?.filter((entry) => entry.source_id) ?? []
  return (
    <main className={`journal-page drop-zone${drop.over ? ' drop-zone-over' : ''}`} {...drop.handlers}>
      {drop.over && (
        <p className="drop-zone-note" aria-hidden="true">
          Drop it to add it to the journal
        </p>
      )}
      <header>
        <h1>Journal</h1>
        <p className="lede">Write, speak, photograph a page you wrote by hand, or add a file. What you write is kept as you go; when you are done, it is read for the atlas.</p>
      </header>
      <div className="journal-ways">
        <button type="button" onClick={() => write()} disabled={busy}>
          Write
        </button>
        <Recorder onKept={(entryId) => navigate(`/journal/${entryId}`)} />
        <FilePicker
          label="Photograph a page"
          fieldLabel="A picture of a page"
          accept="image/*"
          disabled={busy}
          onFile={add}
        />
        <FilePicker label="Add a file" fieldLabel="A file to add" accept={ACCEPTED} disabled={busy} onFile={add} />
      </div>
      <p className="journal-hint journal-drop-hint">
        {busy ? 'Working…' : 'A text file, a recording or a picture of a page can also be dropped anywhere here.'}
      </p>
      {prompt && (
        <section className="journal-prompt" aria-label="A prompt from Ljós">
          <Ljos size={56} decorative />
          <div>
            <p className="eyebrow">Ljós asks</p>
            <p className="journal-prompt-text">{prompt.text}</p>
            <button type="button" className="quiet" onClick={() => write('guided')} disabled={busy}>
              Write from this
            </button>
          </div>
        </section>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {entries && entries.length === 0 && <p className="muted">Nothing written yet.</p>}
      {drafts.length > 0 && <EntryList id="journal-drafts" heading="Drafts" entries={drafts} />}
      {sent.length > 0 && <EntryList id="journal-entries" heading="Entries" entries={sent} />}
    </main>
  )
}

function EntryList({ id, heading, entries }: { id: string; heading: string; entries: JournalEntrySummary[] }) {
  return (
    <section aria-labelledby={id}>
      <h2 id={id} className="eyebrow">
        {heading}
      </h2>
      <ul className="source-list journal-list">
        {entries.map((entry) => (
          <li key={entry.id}>
            <Link to={`/journal/${entry.id}`} className="source-card">
              <span className="source-icon">
                <Icon name={WAY_ICONS[entry.way]} size={16} />
              </span>
              <span className="source-card-text">
                <span className="source-card-title">{entry.title || entry.excerpt || WAY_LABELS[entry.way]}</span>
                <span className="source-card-meta">
                  {formatDate(entry.occurred_at)} · {entryState(entry)}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
