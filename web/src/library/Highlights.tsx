import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Highlight, type LibraryItem } from '../api/client'
import { said } from './labels'

/**
 * The passages the owner marked in one item. A passage is the author's words: it is
 * kept here and goes nowhere else. What the owner writes about it is theirs, and
 * becomes a note in the atlas.
 */
export default function Highlights({ item, onChange }: { item: LibraryItem; onChange: (item: LibraryItem) => void }) {
  const [text, setText] = useState('')
  const [location, setLocation] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    setError(null)
    try {
      const made = unwrap(
        await api.POST('/api/v1/library/{item_id}/highlights', { params: { path: { item_id: item.id } }, body: { text, location, note } }),
      )
      onChange({ ...item, highlights: [...item.highlights, made], highlight_count: item.highlight_count + 1 })
      setText('')
      setLocation('')
      setNote('')
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    } finally {
      setBusy(false)
    }
  }

  async function remove(highlight: Highlight) {
    if (!window.confirm('Remove this highlight? A note you wrote on it stays: it is a source of its own.')) return
    try {
      const answer = await api.DELETE('/api/v1/library/{item_id}/highlights/{highlight_id}', {
        params: { path: { item_id: item.id, highlight_id: highlight.id } },
      })
      if (!answer.response.ok) throw new Error('Could not remove it.')
      onChange({ ...item, highlights: item.highlights.filter((one) => one.id !== highlight.id), highlight_count: item.highlight_count - 1 })
    } catch (failure) {
      setError(said(failure, 'Could not remove it.'))
    }
  }

  return (
    <div className="library-highlights">
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {item.highlights.length > 0 && (
        <ul className="therapy-list" aria-label={`Highlights from ${item.title}`}>
          {item.highlights.map((highlight) => (
            <li key={highlight.id} className="therapy-item">
              <blockquote className="library-passage">{highlight.text}</blockquote>
              <p className="muted">
                {highlight.location && `${highlight.location} · `}
                {highlight.note_source_id ? <Link to={`/sources/${highlight.note_source_id}`}>Your note on it</Link> : 'No note of yours'}
                {' · '}
                <button type="button" className="quiet small" onClick={() => remove(highlight)}>
                  Remove
                </button>
              </p>
            </li>
          ))}
        </ul>
      )}
      <form className="stack med-add" onSubmit={add} aria-label={`Add a highlight to ${item.title}`}>
        <label>
          A passage, in the author’s words
          <textarea value={text} maxLength={5000} rows={3} onChange={(event) => setText(event.target.value)} required />
        </label>
        <label>
          Where it is (a page, a chapter, a minute)
          <input type="text" value={location} maxLength={80} onChange={(event) => setLocation(event.target.value)} />
        </label>
        <label>
          What it made you think, in your own words
          <textarea value={note} maxLength={20000} rows={3} onChange={(event) => setNote(event.target.value)} />
        </label>
        <p className="muted">The passage stays here and is never read into your atlas. Only your own note is.</p>
        <div className="row">
          <button type="submit" disabled={busy || !text.trim()}>
            Keep this highlight
          </button>
        </div>
      </form>
    </div>
  )
}
