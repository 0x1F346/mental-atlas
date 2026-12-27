import { type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

import { Icon } from '../icons'
import { keepsEscape } from './escape'

/** How long a page takes to leave, in step with `over-leave` in the stylesheet. */
const LEAVE_MS = 180

/**
 * A page laid over the atlas (D-135). The atlas stays where it was underneath, dimmed, and
 * its panels are eased away. A press on the dimmed atlas beside the page puts the page away
 * and brings the atlas back as it was left. So do the cross and Escape, unless the page was
 * opened from another: then they go one step `back`, to where the owner came from (D-170).
 */
interface Props {
  onClose: () => void
  /** The step back, and what it leads to in words. */
  back?: { to: string; go: () => void } | null
  children: ReactNode
}

export default function Over({ onClose, back = null, children }: Props) {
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

  const dismiss = back ? back.go : close

  // Listened for from the moment the page is on screen, not a little later: a key pressed
  // while the atlas under it is still being drawn is not lost.
  useLayoutEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || keepsEscape(event.target)) return
      // Words that are being written are not thrown away by one key.
      const writing = [...(body.current?.querySelectorAll('textarea') ?? [])].some((box) => box.value.trim() !== '')
      if (!writing) dismiss()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [dismiss])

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
      {/* Drawn in the corner of the page, and outside it here, so it stays while the page scrolls. */}
      <button
        type="button"
        className={`icon-button over-close no-print${leaving ? ' leaving' : ''}`}
        aria-label={back ? `Back to ${back.to}` : 'Return to your atlas'}
        title={`Back to ${back?.to ?? 'your atlas'} (Esc)`}
        onClick={dismiss}
      >
        <Icon name="close" size={18} />
      </button>
    </>
  )
}
