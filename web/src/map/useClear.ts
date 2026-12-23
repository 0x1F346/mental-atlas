import { type RefObject, useLayoutEffect, useState } from 'react'

import type { Clear } from './types'
import { NO_CLEAR, PHONE } from './view'

/**
 * Which part of the window no panel covers, so that what is chosen comes to rest where it
 * can be seen. Panels say they are in the way with `data-clear`: `side` stands on the left
 * (at the foot of the screen on a phone) and `top` hangs from the top.
 */
export function useClear(ref: RefObject<HTMLElement | null>): Clear {
  const [clear, setClear] = useState(NO_CLEAR)
  useLayoutEffect(() => {
    const page = ref.current
    if (!page || typeof ResizeObserver === 'undefined') return
    const measure = () => {
      const { innerWidth: width, innerHeight: height } = window
      const side = page.querySelector('[data-clear="side"]')?.getBoundingClientRect()
      const top = page.querySelector('[data-clear="top"]')?.getBoundingClientRect()
      const phone = width <= PHONE
      const next: Clear = {
        left: side && !phone ? Math.round(side.right) : 0,
        right: 0,
        top: Math.round(Math.max(page.getBoundingClientRect().top, top?.bottom ?? 0)),
        // A sheet pulled right up leaves some sky all the same.
        bottom: side && phone ? Math.round(Math.min(height * 0.6, height - side.top)) : 0,
      }
      setClear((before) =>
        before.left === next.left && before.top === next.top && before.bottom === next.bottom ? before : next,
      )
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(page)
    for (const panel of page.querySelectorAll('[data-clear]')) observer.observe(panel)
    window.addEventListener('resize', measure)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measure)
    }
  })
  return clear
}
