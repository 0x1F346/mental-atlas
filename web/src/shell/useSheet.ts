import { type RefObject, useEffect, useRef } from 'react'

/** Faster than this, in pixels for each millisecond, and a short pull is enough. */
const FLICK = 0.45
/** This much of its own height pulled down, and it is put away. */
const ENOUGH = 0.28
const LEAVE_MS = 200
const BACK_MS = 260
const EASE = 'cubic-bezier(0.2, 0.8, 0.2, 1)'
/** What a finger moves for itself. */
const OWN = 'input[type="range"], textarea, select, audio, [data-still], .chapters'

interface Pull {
  /** Pulled down far enough, or flicked. */
  down?: () => void
  /** Pushed up. Without it the sheet gives a little and comes back. */
  up?: () => void
  /** It goes off the foot of the screen before `down` is called. For a sheet that is then gone. */
  leaves?: boolean
}

/** The part of the sheet under the finger that scrolls by itself, if any. */
function scrollerAt(target: Element, sheet: HTMLElement): HTMLElement | null {
  for (let at: Element | null = target; at; at = at.parentElement) {
    if (at instanceof HTMLElement && at.scrollHeight > at.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(at).overflowY)) return at
    if (at === sheet) return null
  }
  return null
}

/**
 * A sheet at the foot of a phone's screen follows the finger, and is put away by a pull or a
 * flick downwards (D-182). What scrolls inside it scrolls first: only from its top does a
 * pull move the sheet. It is always possible to do the same with a press, too.
 */
export function usePull(ref: RefObject<HTMLElement | null>, on: boolean, pull: Pull) {
  const latest = useRef(pull)
  useEffect(() => {
    latest.current = pull
  })
  useEffect(() => {
    const sheet = ref.current
    if (!on || !sheet) return
    let start: { x: number; y: number; at: number; scroller: HTMLElement | null } | null = null
    let moving = false
    let from = 0
    let gone = 0

    const still = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const settle = () => {
      sheet.style.transition = still() ? '' : `transform ${BACK_MS}ms ${EASE}`
      sheet.style.transform = ''
      window.setTimeout(() => (sheet.style.transition = ''), BACK_MS)
    }
    const begin = (event: TouchEvent) => {
      const target = event.target as Element
      if (event.touches.length !== 1 || !event.touches[0] || target.closest(OWN)) return
      const { clientX: x, clientY: y } = event.touches[0]
      start = { x, y, at: performance.now(), scroller: scrollerAt(target, sheet) }
      moving = false
    }
    const move = (event: TouchEvent) => {
      const finger = event.touches[0]
      if (!start || !finger) return
      if (event.touches.length > 1) return end()
      const dx = finger.clientX - start.x
      const dy = finger.clientY - start.y
      if (!moving) {
        if (Math.hypot(dx, dy) < 7) return
        const scrolls = start.scroller !== null && (dy < 0 || start.scroller.scrollTop > 0)
        // Sideways, or something inside it that has further to go: not for the sheet.
        if (Math.abs(dx) > Math.abs(dy) || (scrolls && !(dy < 0 && latest.current.up)) || (dy < 0 && !latest.current.up)) {
          start = null
          return
        }
        moving = true
        from = new DOMMatrixReadOnly(getComputedStyle(sheet).transform).m42
        start.y = finger.clientY
        start.at = performance.now()
        sheet.style.transition = 'none'
      }
      if (event.cancelable) event.preventDefault()
      const by = finger.clientY - start.y
      // Upwards it stops where it is whole, and gives a little beyond that.
      const to = from + by
      sheet.style.transform = `translateY(${to < 0 ? to / 6 : to}px)`
    }
    const end = (event?: TouchEvent) => {
      const began = start
      start = null
      if (!moving || !began) return
      moving = false
      const by = (event?.changedTouches[0]?.clientY ?? began.y) - began.y
      const speed = by / Math.max(1, performance.now() - began.at)
      const { down, up, leaves } = latest.current
      if (down && by > 0 && (speed > FLICK || by > sheet.offsetHeight * ENOUGH)) {
        if (!leaves || still()) {
          settle()
          down()
          return
        }
        sheet.style.transition = `transform ${LEAVE_MS}ms ease-in`
        sheet.style.transform = 'translateY(100%)'
        gone = window.setTimeout(down, LEAVE_MS)
        return
      }
      settle()
      if (up && by < 0 && (speed < -FLICK || by < -40)) up()
    }
    sheet.addEventListener('touchstart', begin, { passive: true })
    sheet.addEventListener('touchmove', move, { passive: false })
    sheet.addEventListener('touchend', end)
    sheet.addEventListener('touchcancel', end)
    return () => {
      window.clearTimeout(gone)
      sheet.removeEventListener('touchstart', begin)
      sheet.removeEventListener('touchmove', move)
      sheet.removeEventListener('touchend', end)
      sheet.removeEventListener('touchcancel', end)
      sheet.style.transform = ''
      sheet.style.transition = ''
    }
  }, [ref, on])
}

const STOPS = 'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)'

/** A window that everything else waits for: it has the keyboard, keeps Tab, and Escape puts it away. */
export function useModal(ref: RefObject<HTMLElement | null>, onClose: () => void) {
  const latest = useRef(onClose)
  useEffect(() => {
    latest.current = onClose
  })
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    // The window itself takes the keyboard, so what it says is read before any answer to it.
    ref.current?.focus({ preventScroll: true })
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        latest.current()
        return
      }
      if (event.key !== 'Tab' || !ref.current) return
      // Tab stays in it while it is open.
      const stops = [...ref.current.querySelectorAll<HTMLElement>(STOPS)]
      const first = stops[0]
      const last = stops.at(-1)
      if (!first || !last) return
      if (event.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('keydown', onKey, true)
      before?.focus?.({ preventScroll: true })
    }
  }, [ref])
}
