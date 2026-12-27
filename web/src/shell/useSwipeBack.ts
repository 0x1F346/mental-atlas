import { type RefObject, useEffect, useRef } from 'react'

/** A pull has to begin this close to the left edge. */
const EDGE = 26
/** Pulled this far over, or flicked, and the page goes. */
const ENOUGH = 0.32
const FLICK = 0.4
const BACK_MS = 220

/**
 * The way back a hand already knows from an iPhone: a pull from the left edge moves the page
 * aside (D-182). Android has the same of its own, which the app hears as its back button.
 */
export function useSwipeBack(ref: RefObject<HTMLElement | null>, on: boolean, back: () => void) {
  const latest = useRef(back)
  useEffect(() => {
    latest.current = back
  })
  useEffect(() => {
    const page = ref.current
    if (!on || !page) return
    let start: { x: number; y: number; at: number } | null = null
    let moving = false
    const begin = (event: TouchEvent) => {
      const finger = event.touches[0]
      start = event.touches.length === 1 && finger && finger.clientX <= EDGE ? { x: finger.clientX, y: finger.clientY, at: performance.now() } : null
      moving = false
    }
    const move = (event: TouchEvent) => {
      const finger = event.touches[0]
      if (!start || !finger) return
      const dx = finger.clientX - start.x
      if (!moving) {
        const dy = Math.abs(finger.clientY - start.y)
        if (Math.max(Math.abs(dx), dy) < 7) return
        if (dx < dy) {
          start = null
          return
        }
        moving = true
      }
      if (event.cancelable) event.preventDefault()
      page.style.transform = `translateX(${Math.max(0, dx)}px)`
    }
    const end = (event: TouchEvent) => {
      const began = start
      start = null
      if (!moving || !began) return
      moving = false
      const dx = (event.changedTouches[0]?.clientX ?? began.x) - began.x
      const far = dx > page.offsetWidth * ENOUGH || dx / Math.max(1, performance.now() - began.at) > FLICK
      page.style.transition = `transform ${BACK_MS}ms cubic-bezier(0.2, 0.8, 0.2, 1)`
      page.style.transform = ''
      window.setTimeout(() => (page.style.transition = ''), BACK_MS)
      if (far && event.type === 'touchend') latest.current()
    }
    page.addEventListener('touchstart', begin, { passive: true })
    page.addEventListener('touchmove', move, { passive: false })
    page.addEventListener('touchend', end)
    page.addEventListener('touchcancel', end)
    return () => {
      page.removeEventListener('touchstart', begin)
      page.removeEventListener('touchmove', move)
      page.removeEventListener('touchend', end)
      page.removeEventListener('touchcancel', end)
    }
  }, [ref, on])
}
