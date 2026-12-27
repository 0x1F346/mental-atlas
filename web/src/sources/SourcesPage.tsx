import { type ReactNode, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Source } from '../api/client'
import { Icon } from '../icons'
import Pager from '../shell/Pager'
import { formatDate, formatTime, isSettled, KIND_ICONS, KIND_LABELS, KIND_SHORT, STATUS_LABELS } from './labels'

const PER_PAGE = 12

/** Everything the atlas is drawn from: found by a word or a kind, a page at a time (D-171). */
export default function SourcesPage() {
  const [sources, setSources] = useState<Source[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  // In the address, so that coming back from a source comes back to the same list.
  const [params, setParams] = useSearchParams()
  const words = params.get('find') ?? ''
  const asked = params.get('kind') ?? ''

  // Asked again while anything is still being worked on.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    let cancelled = false
    async function load() {
      try {
        const rows = unwrap(await api.GET('/api/v1/sources'))
        if (cancelled) return
        setSources(rows)
        setError(null)
        if (rows.some((row) => !isSettled(row.status))) timer = setTimeout(load, 2000)
      } catch {
        if (!cancelled) setError('Could not load sources.')
      }
    }
    load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [])

  function change(changes: Record<string, string>) {
    const next = new URLSearchParams(params)
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setParams(next, { replace: true })
  }

  const inProgress = sources?.filter((source) => source.status !== 'ready') ?? []
  const ready = sources?.filter((source) => source.status === 'ready') ?? []
  const kinds = [...new Set(ready.map((source) => source.kind))]
  const kind = kinds.find((one) => one === asked)
  const found = ready.filter(
    (source) =>
      (!kind || source.kind === kind) && source.title.toLocaleLowerCase().includes(words.trim().toLocaleLowerCase()),
  )
  const pages = Math.max(1, Math.ceil(found.length / PER_PAGE))
  const page = Math.min(Math.max(0, (Number(params.get('page')) || 1) - 1), pages - 1)
  const pager = <Pager page={page} pages={pages} of="sources" onPage={(to) => change({ page: to ? String(to + 1) : '' })} />

  return (
    <main className="page sources-page">
      <header className="sources-head">
        <h1>Sources</h1>
        <p className="lede">Everything your atlas is drawn from. Each rune traces back to words in one of these.</p>
        <Link to="/sources/new" className="button-link">
          <Icon name="plus" size={15} />
          Add a source
        </Link>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {sources && sources.length === 0 && <p className="muted">Nothing has been added yet.</p>}
      {inProgress.length > 0 && <SourceList id="in-progress" heading="In Review" sources={inProgress} />}
      {ready.length > 0 && (
        <>
          <SourceList id="in-atlas" heading="In your atlas" sources={found.slice(page * PER_PAGE, (page + 1) * PER_PAGE)}>
            {ready.length > PER_PAGE && (
              <div className="sources-tools">
                <input
                  type="search"
                  value={words}
                  onChange={(event) => change({ find: event.target.value, page: '' })}
                  placeholder="Find by title"
                  aria-label="Find a source by its title"
                />
                {kinds.length > 1 && (
                  <select
                    value={kind ?? ''}
                    onChange={(event) => change({ kind: event.target.value, page: '' })}
                    aria-label="Kind of source"
                  >
                    <option value="">Every kind</option>
                    {kinds.map((one) => (
                      <option key={one} value={one}>
                        {KIND_SHORT[one]}
                      </option>
                    ))}
                  </select>
                )}
                {pager}
              </div>
            )}
          </SourceList>
          {found.length === 0 && <p className="muted">No source fits that.</p>}
        </>
      )}
    </main>
  )
}

function SourceList(props: { id: string; heading: string; sources: Source[]; children?: ReactNode }) {
  return (
    <section aria-labelledby={props.id} className="sources-group">
      <h2 id={props.id} className="eyebrow">
        {props.heading}
      </h2>
      {props.children}
      <ul className="source-list">
        {props.sources.map((source) => (
          <li key={source.id}>
            <Link to={`/sources/${source.id}`} className="source-card">
              <span className="source-icon">
                <Icon name={KIND_ICONS[source.kind]} size={16} />
              </span>
              <span className="source-card-text">
                <span className="source-card-title">{source.title}</span>
                <span className="source-card-meta">
                  {KIND_LABELS[source.kind]} · {formatDate(source.occurred_at)}
                  {source.duration_ms ? ` · ${formatTime(source.duration_ms)}` : ''}
                  {source.status !== 'ready' && ` · ${STATUS_LABELS[source.status]}`}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
