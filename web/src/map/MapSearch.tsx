import { type FormEvent, useEffect, useState } from 'react'

import { api, type Schemas, unwrap } from '../api/client'
import { Icon, typeIcon } from '../icons'
import { TYPE_LABELS } from './appearance'

export type SearchHit = Schemas['SearchHit']

const DELAY_MS = 200
const LISTED = 8

interface Props {
  /** The concepts found, or null when the box is empty and nothing should be lit. */
  onResults: (hits: SearchHit[] | null) => void
  onSelect: (id: string) => void
  /** The colour of the part of life a concept belongs to. */
  colourOf?: (id: string) => string | undefined
}

function reason(hit: SearchHit): string {
  if (hit.matched === 'alias') return `also called ${hit.alias}`
  if (hit.matched === 'description') return 'in its description'
  return TYPE_LABELS[hit.type]
}

/** Find concepts by name, other name or description. Matches light up on the map. */
export default function MapSearch({ onResults, onSelect, colourOf }: Props) {
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<SearchHit[] | null>(null)
  const [step, setStep] = useState(-1)

  useEffect(() => {
    const q = query.trim()
    let cancelled = false
    const timer = setTimeout(
      () => {
        if (!q) {
          setHits(null)
          onResults(null)
          return
        }
        api
          .POST('/api/v1/search', { body: { q } })
          .then((result) => {
            if (cancelled) return
            const found = unwrap(result)
            setHits(found)
            setStep(-1)
            onResults(found)
          })
          .catch(() => !cancelled && setHits([]))
      },
      q ? DELAY_MS : 0,
    )
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [query, onResults])

  // Enter steps through the matches, selecting each in turn.
  function next(event: FormEvent) {
    event.preventDefault()
    if (!hits || hits.length === 0) return
    const index = (step + 1) % hits.length
    const hit = hits[index]
    if (!hit) return
    setStep(index)
    onSelect(hit.id)
  }

  return (
    <form className="map-search" role="search" onSubmit={next}>
      <label className="visually-hidden" htmlFor="map-search">
        Search the atlas
      </label>
      <input
        id="map-search"
        type="search"
        placeholder="Search the atlas"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        autoComplete="off"
      />
      {hits && (
        <span className="map-count" role="status" data-testid="search-count">
          {hits.length === 0 ? 'Nothing found' : `${hits.length} found${hits.length > 1 ? ' · Enter for the next' : ''}`}
        </span>
      )}
      {hits && hits.length > 0 && (
        <ul className="search-results" aria-label="Found">
          {hits.slice(0, LISTED).map((hit, index) => (
            <li key={hit.id}>
              <button
                type="button"
                className="chip"
                aria-pressed={index === step}
                onClick={() => {
                  setStep(index)
                  onSelect(hit.id)
                }}
              >
                <span style={{ color: colourOf?.(hit.id) }}>
                  <Icon name={typeIcon(hit.type)} size={14} />
                </span>
                {hit.name}
                <span className="muted">{reason(hit)}</span>
              </button>
            </li>
          ))}
          {hits.length > LISTED && <li className="muted">and {hits.length - LISTED} more, lit in your universe</li>}
        </ul>
      )}
    </form>
  )
}
