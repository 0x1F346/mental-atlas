import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type UnsortedGroup, type UnsortedItem } from '../api/client'
import { TYPE_LABELS } from '../map/appearance'
import type { EvidenceItem } from '../map/types'
import { Quote } from './DerivedCards'

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

function Item({ item }: { item: UnsortedItem }) {
  const [open, setOpen] = useState(false)
  const [quotes, setQuotes] = useState<EvidenceItem[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!open || quotes) return
    let cancelled = false
    api
      .GET('/api/v1/unsorted/{node_id}/evidence', { params: { path: { node_id: item.id } } })
      .then((result) => !cancelled && setQuotes(unwrap(result).items))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [open, quotes, item.id])

  return (
    <li>
      <article className="derived-card unsorted-item" aria-label={item.name}>
        <h3>{item.name}</h3>
        {item.description && <p>{item.description}</p>}
        {item.reason && <p className="muted">Why it fitted nothing: {item.reason}</p>}
        <p className="muted">
          {count(item.evidence_count, 'quote', 'quotes')} from {count(item.source_count, 'source', 'sources')}
        </p>
        <button type="button" className="quiet small" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide the quotes' : 'Show the quotes'}
        </button>
        {open && failed && (
          <p role="alert" className="error">
            Could not load the quotes.
          </p>
        )}
        {open && quotes && (
          <ul className="quotes" aria-label={`Quotes behind ${item.name}`}>
            {quotes.map((quote) => (
              <Quote key={quote.id} item={quote} />
            ))}
          </ul>
        )}
      </article>
    </li>
  )
}

/** The unsorted tray: what was said and fitted no type, grouped by the type suggested for it. */
export default function UnsortedPage() {
  const [groups, setGroups] = useState<UnsortedGroup[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/unsorted')
      .then((result) => !cancelled && setGroups(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="page unsorted-page">
      <h1>Unsorted</h1>
      <p className="lede">
        Things that were said and fitted none of the atlas's types. They are kept off your <Link to="/atlas">map</Link>
        . They are grouped by the type that was suggested for them, so a large group shows what the atlas has no word
        for yet.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load the unsorted items.
        </p>
      )}
      {groups?.length === 0 && <p className="muted">Nothing is unsorted.</p>}
      {groups?.map((group) => (
        <section key={group.suggested_type} className="unsorted-group" aria-label={group.suggested_type || 'No type suggested'}>
          <h2>
            {group.suggested_type || 'No type suggested'}
            <span className="muted">{group.items.length}</span>
          </h2>
          {group.known_type && (
            <p className="muted">
              The atlas already has the type {TYPE_LABELS[group.known_type]}. These did not pass a check on the way in.
            </p>
          )}
          <ul className="unsorted-list">
            {group.items.map((item) => (
              <Item key={item.id} item={item} />
            ))}
          </ul>
        </section>
      ))}
    </main>
  )
}
