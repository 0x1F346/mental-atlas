import { useCallback, useEffect, useState, type FormEvent } from 'react'

import { api, unwrap, type LibraryItem } from '../api/client'
import Highlights from './Highlights'
import { KIND_LABELS, KINDS, said, STATE_LABELS, STATES } from './labels'
import Recommendations from './Recommendations'

/**
 * The library (plan v2 section 9.10): books, articles, podcasts and videos, each with
 * where the owner is with it and their own reason. It keeps no count of what was
 * finished and sets no pace.
 */
export default function LibraryPage() {
  const [items, setItems] = useState<LibraryItem[] | null>(null)
  const [open, setOpen] = useState<LibraryItem | null>(null)
  const [title, setTitle] = useState('')
  const [creator, setCreator] = useState('')
  const [kind, setKind] = useState<LibraryItem['kind']>('book')
  const [why, setWhy] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/library')
      .then((result) => !cancelled && setItems(unwrap(result).items))
      .catch(() => !cancelled && setError('Could not load this page.'))
    return () => {
      cancelled = true
    }
  }, [version])

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/library', { body: { kind, title, creator, why, state: 'want' } }))
      setTitle('')
      setCreator('')
      setWhy('')
      refresh()
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    } finally {
      setBusy(false)
    }
  }

  async function show(item: LibraryItem) {
    if (open?.id === item.id) {
      setOpen(null)
      return
    }
    setError(null)
    try {
      setOpen(unwrap(await api.GET('/api/v1/library/{item_id}', { params: { path: { item_id: item.id } } })))
    } catch {
      setError('Could not load its highlights.')
    }
  }

  async function move(item: LibraryItem, state: LibraryItem['state']) {
    setError(null)
    try {
      const changed = unwrap(await api.PATCH('/api/v1/library/{item_id}', { params: { path: { item_id: item.id } }, body: { state } }))
      setItems((before) => (before ?? []).map((one) => (one.id === item.id ? { ...changed, highlights: [] } : one)))
      if (open?.id === item.id) setOpen(changed)
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    }
  }

  async function remove(item: LibraryItem) {
    if (!window.confirm(`Remove ${item.title}? Its highlights go with it. Notes you wrote on them stay: each is a source of its own.`)) return
    try {
      const answer = await api.DELETE('/api/v1/library/{item_id}', { params: { path: { item_id: item.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
      if (open?.id === item.id) setOpen(null)
      refresh()
    } catch (failure) {
      setError(said(failure, 'Could not remove it.'))
    }
  }

  function changed(item: LibraryItem) {
    setOpen(item)
    setItems((before) => (before ?? []).map((one) => (one.id === item.id ? { ...one, highlight_count: item.highlight_count } : one)))
  }

  return (
    <main className="page therapy-page library-page">
      <h1>Library</h1>
      <p className="lede">
        What you read, listen to and watch, and why. Passages you mark are kept as the author wrote them. Only what you write about
        them enters your atlas.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <Recommendations onSaved={refresh} />
      <section aria-labelledby="library-items-heading" className="therapy-section">
        <h2 id="library-items-heading">Your library</h2>
        {items && items.length === 0 && <p className="muted">Nothing here yet.</p>}
        {items && items.length > 0 && (
          <ul className="therapy-list" aria-label="Your library">
            {items.map((item) => (
              <li key={item.id} className="therapy-item">
                <p className="med-what">
                  <span className="med-name">{item.title}</span>
                  <span className="muted">
                    {item.creator && ` · ${item.creator}`} · {KIND_LABELS[item.kind]}
                  </span>
                </p>
                {item.why && <p>{item.why}</p>}
                <div className="row">
                  <label>
                    <span className="visually-hidden">Where you are with {item.title}</span>
                    <select value={item.state} onChange={(event) => move(item, event.target.value as LibraryItem['state'])}>
                      {STATES.map((state) => (
                        <option key={state} value={state}>
                          {STATE_LABELS[state]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button type="button" className="quiet small" aria-expanded={open?.id === item.id} onClick={() => show(item)}>
                    {open?.id === item.id ? 'Hide highlights' : item.highlight_count > 0 ? 'Highlights' : 'Add a highlight'}
                  </button>
                  <button type="button" className="quiet small danger" aria-label={`Remove ${item.title}`} onClick={() => remove(item)}>
                    Remove
                  </button>
                </div>
                {open?.id === item.id && <Highlights item={open} onChange={changed} />}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="library-new-heading" className="therapy-section">
        <h2 id="library-new-heading">Add something</h2>
        <form className="stack med-add" onSubmit={add} aria-label="Add to the library">
          <label>
            Title
            <input type="text" value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label>
            By
            <input type="text" value={creator} maxLength={200} onChange={(event) => setCreator(event.target.value)} />
          </label>
          <label>
            What it is
            <select value={kind} onChange={(event) => setKind(event.target.value as LibraryItem['kind'])}>
              {KINDS.map((one) => (
                <option key={one} value={one}>
                  {KIND_LABELS[one]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Why, in your own words
            <textarea value={why} maxLength={2000} rows={2} onChange={(event) => setWhy(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !title.trim()}>
              Add to my library
            </button>
          </div>
        </form>
      </section>
    </main>
  )
}
