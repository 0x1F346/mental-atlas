import { type ReactNode, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Settings } from '../api/client'
import type { MapDocument } from '../map/types'

type Name = Settings['hints_seen'][number]

interface Hint {
  name: Name
  says: ReactNode
  /** Whether what it explains is there to be seen. */
  when: (atlas: MapDocument, waiting: number) => boolean
}

const HINTS: Hint[] = [
  {
    name: 'review',
    says: (
      <>
        What was found in what you added waits for you in <Link to="/review">Review</Link>. Nothing reaches your atlas
        until you have looked at it.
      </>
    ),
    when: (_, waiting) => waiting > 0,
  },
  {
    name: 'rune',
    says: 'Each light is a rune: something you have said, felt or done. Press one to read your own words behind it.',
    when: (atlas) => atlas.landmarks.some((mark) => !mark.is_self),
  },
  {
    name: 'constellation',
    says: 'Runes that belong together form a constellation. Go into a part of your life to see them, and give one a name of your own if you like.',
    when: (atlas) => atlas.constellations.length > 0,
  },
  {
    name: 'ljos',
    says: 'This is Ljós, in the corner. He knows what is in your atlas, and you can talk with him about any of it, or about today.',
    when: () => true,
  },
]

/** Remembers which hints have been put away. When that fails they come back another day. */
function keepSeen(seen: Name[]) {
  void api.PUT('/api/v1/settings', { body: { review_modes: {}, hints_seen: seen } }).catch(() => undefined)
}

/**
 * Teaches the atlas as it fills: one thing at a time, once each, when it is first there
 * (D-153). Nothing waits for it and nothing is blocked by it.
 */
export default function Hints({ atlas, waiting }: { atlas: MapDocument; waiting: number }) {
  // Null until it is known what was put away, so that nothing is explained twice.
  const [seen, setSeen] = useState<Name[] | null>(null)
  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/settings')
      .then((result) => !cancelled && setSeen(unwrap(result).hints_seen ?? null))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  const hint = seen && HINTS.find(({ name, when }) => !seen.includes(name) && when(atlas, waiting))
  if (!seen || !hint) return null
  const putAway = (names: Name[]) => {
    setSeen(names)
    keepSeen(names)
  }
  return (
    <aside className="teach glass no-print" aria-label="A hint" aria-live="polite">
      <p>{hint.says}</p>
      <div className="row">
        <button type="button" className="small" onClick={() => putAway([...seen, hint.name])}>
          Got it
        </button>
        <button type="button" className="quiet small" onClick={() => putAway(HINTS.map(({ name }) => name))}>
          No more hints
        </button>
        <Link to="/how">How this works</Link>
      </div>
    </aside>
  )
}
