import { useEffect, useMemo, useRef, useState } from 'react'

import { Icon } from '../icons'
import { cut } from './find'

interface Props {
  turns: { id: string; text: string }[]
  words: string
  onWords: (words: string) => void
  /** The turn that is stood at now, or none. */
  onAt: (id: string | null) => void
  onClose: () => void
}

/** Finds words in the conversation that is open, newest first, one step at a time (D-177). */
export function TalkSearch({ turns, words, onWords, onAt, onClose }: Props) {
  const root = useRef<HTMLDivElement>(null)
  const found = useMemo(
    () => (words.trim() ? turns.filter((turn) => cut(turn.text, words).some((piece) => piece.hit)) : []),
    [turns, words],
  )
  // Counted from the end, for what is looked for was mostly said lately.
  const [back, setBack] = useState(0)
  const at = found.length === 0 ? null : (found[found.length - 1 - (back % found.length)]?.id ?? null)
  useEffect(() => {
    onAt(at)
    if (!at) return
    const talk = root.current?.closest('.talk')
    talk?.querySelector(`[data-turn="${at}"]`)?.scrollIntoView?.({ block: 'center' })
  }, [at, onAt])
  const step = (by: number) => setBack((now) => (now + by + found.length) % Math.max(1, found.length))

  return (
    <div
      ref={root}
      className="talk-search"
      role="search"
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault()
          event.stopPropagation()
          onClose()
        } else if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
          event.preventDefault()
          step(event.shiftKey ? -1 : 1)
        }
      }}
    >
      <input
        type="search"
        autoFocus
        value={words}
        aria-label="Search this conversation"
        placeholder="Search this conversation"
        onChange={(event) => {
          setBack(0)
          onWords(event.target.value)
        }}
      />
      <span className="talk-search-count" role="status">
        {words.trim() && (found.length === 0 ? 'Not found' : `${(back % found.length) + 1} of ${found.length}`)}
      </span>
      <button type="button" className="icon-button up" aria-label="Earlier" title="Earlier (Enter)" disabled={found.length < 2} onClick={() => step(1)}>
        <Icon name="chevron" size={16} />
      </button>
      <button type="button" className="icon-button" aria-label="Later" title="Later (Shift+Enter)" disabled={found.length < 2} onClick={() => step(-1)}>
        <Icon name="chevron" size={16} />
      </button>
    </div>
  )
}

/** A turn's words with what was looked for marked. */
export function Marked({ text, words }: { text: string; words: string }) {
  return cut(text, words).map((piece, index) => (piece.hit ? <mark key={index}>{piece.text}</mark> : piece.text))
}
