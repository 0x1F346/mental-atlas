import { type ReactNode, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

import { Icon } from '../icons'
import { keepsEscape } from './escape'
import { type Guard, GuardContext } from './leaving'
import { usePhone } from './usePhone'
import { useSwipeBack } from './useSwipeBack'

/** How long a page takes to leave, in step with `over-leave` in the stylesheet. */
const LEAVE_MS = 180
/** The row at the top of a page on a phone. */
const BAR_PX = 52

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

  // A page may ask first, as a journal entry does with words in it (D-174).
  const guard = useRef<Guard | null>(null)
  const register = useCallback((next: Guard | null) => {
    guard.current = next
  }, [])
  const through = useCallback((leave: () => void) => (guard.current ? guard.current(leave) : leave()), [])
  const step = back ? back.go : close
  const dismiss = useCallback(() => through(step), [through, step])

  // On a phone a page fills the screen. It has a way back at the top left, where a thumb
  // looks for one, and by a pull from the left edge. Its title moves up into that row once
  // it has been read past (D-182).
  const phone = usePhone()
  const title = usePassedTitle(body, phone)
  useSwipeBack(body, phone, dismiss)

  // Listened for from the moment the page is on screen, not a little later: a key pressed
  // while the atlas under it is still being drawn is not lost.
  useLayoutEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      // A page that asks first is asked from its own box of words too.
      const words = event.target instanceof Element && event.target.matches('textarea, input')
      if (guard.current && words && body.current?.contains(event.target as Node)) return dismiss()
      if (keepsEscape(event.target)) return
      if (guard.current) return dismiss()
      // Words that are being written are not thrown away by one key.
      const writing = [...(body.current?.querySelectorAll('textarea') ?? [])].some((box) => box.value.trim() !== '')
      if (!writing) dismiss()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [dismiss])

  return (
      <div
        ref={body}
        className={`over${leaving ? ' leaving' : ''}`}
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) through(close)
        }}
      >
        <GuardContext value={register}>{children}</GuardContext>
        {/* In the corner of the page, and it stays there: it does not follow what is read (D-173). */}
        {phone && (
          <div className={`over-bar no-print${title ? ' passed' : ''}`}>
            <button type="button" className="icon-button" aria-label={back ? `Back to ${back.to}` : 'Return to your atlas'} onClick={dismiss}>
              <Icon name="chevron" size={24} />
            </button>
            <span aria-hidden="true">{title}</span>
          </div>
        )}
        {!phone && <button
          type="button"
          className="icon-button over-close no-print"
          aria-label={back ? `Back to ${back.to}` : 'Return to your atlas'}
          title={`Back to ${back?.to ?? 'your atlas'} (Esc)`}
          onClick={dismiss}
        >
          <Icon name="close" size={20} />
        </button>}
      </div>
  )
}

/** The page's own title, once it has been scrolled out of sight. */
function usePassedTitle(body: RefObject<HTMLElement | null>, on: boolean): string {
  const [title, setTitle] = useState('')
  useEffect(() => {
    const page = body.current
    if (!on || !page) return
    let due = 0
    const look = () => {
      due = 0
      const heading = page.querySelector('main h1')
      const passed = heading !== null && heading.getBoundingClientRect().bottom < page.getBoundingClientRect().top + BAR_PX
      setTitle(passed ? (heading.textContent ?? '') : '')
    }
    const scrolled = () => {
      due ||= window.requestAnimationFrame(look)
    }
    page.addEventListener('scroll', scrolled, { passive: true })
    return () => {
      page.removeEventListener('scroll', scrolled)
      window.cancelAnimationFrame(due)
    }
  }, [body, on])
  return title
}
