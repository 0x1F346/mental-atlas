import { type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

import { Icon } from '../icons'

/** Inputs that hold no words: Escape is not theirs to keep. */
const NOT_WORDS = new Set(['radio', 'checkbox', 'button', 'submit', 'reset', 'range', 'file', 'color'])

/** How long a page takes to leave, in step with `over-leave` in the stylesheet. */
const LEAVE_MS = 180

/**
 * A page laid over the atlas (D-135). The atlas stays where it was underneath, dimmed, and
 * its panels are eased away. The cross in the corner, Escape, or a press on the dimmed
 * atlas beside the page puts the page away and brings the atlas back as it was left.
 */
export default function Over({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  const [leaving, setLeaving] = useState(false)
  const timer = useRef<number | null>(null)
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => () => void (timer.current !== null && window.clearTimeout(timer.current)), [])

  const close = useCallback(() => {
    if (timer.current !== null) return
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (still) {
      onClose()
      return
    }
    setLeaving(true)
    timer.current = window.setTimeout(onClose, LEAVE_MS)
  }, [onClose])

  // Listened for from the moment the page is on screen, not a little later: a key pressed
  // while the atlas under it is still being drawn is not lost.
  useLayoutEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      // Escape in a box of words, or in a window of its own, belongs to that.
      const target = event.target as Element | null
      if (target?.closest?.('textarea, select, [role="dialog"], [role="alertdialog"], [contenteditable="true"]')) return
      if (target instanceof HTMLInputElement && !NOT_WORDS.has(target.type)) return
      // Words that are being written are not thrown away by one key.
      const writing = [...(body.current?.querySelectorAll('textarea') ?? [])].some((box) => box.value.trim() !== '')
      if (!writing) close()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [close])

  return (
    <>
      <div
        ref={body}
        className={`over${leaving ? ' leaving' : ''}`}
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) close()
        }}
      >
        {children}
      </div>
      {/* Outside the page, so it keeps its corner while the page scrolls under it. */}
      <button
        type="button"
        className={`icon-button over-close no-print${leaving ? ' leaving' : ''}`}
        aria-label="Return to your atlas"
        title="Back to your atlas (Esc)"
        onClick={close}
      >
        <Icon name="close" size={18} />
      </button>
    </>
  )
}
