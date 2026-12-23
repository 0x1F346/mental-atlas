import { type RefObject, useLayoutEffect, useState } from 'react'

import type { Clear } from './types'
import { NO_CLEAR, PHONE } from './view'

/**
 * Which part of the window no panel covers, so that what is chosen comes to rest where it
 * can be seen. Panels say they are in the way with `data-clear`: `side` stands on the left
 * and `detail` on the right (both at the foot of the screen on a phone), and `top` hangs
 * from the top.
 */
export function useClear(ref: RefObject<HTMLElement | null>): Clear {
  const [clear, setClear] = useState(NO_CLEAR)
  useLayoutEffect(() => {
    const page = ref.current
    if (!page || typeof ResizeObserver === 'undefined') return
    const measure = () => {
      const { innerWidth: width, innerHeight: height } = window
      const side = page.querySelector('[data-clear="side"]')?.getBoundingClientRect()
      const detail = page.querySelector('[data-clear="detail"]')?.getBoundingClientRect()
      const top = page.querySelector('[data-clear="top"]')?.getBoundingClientRect()
      // On a phone both are sheets at the foot of the screen; the taller one is what covers.
      const sheetTop = Math.min(side?.top ?? height, detail?.top ?? height)
      const phone = width <= PHONE
      const next: Clear = {
        left: side && !phone ? Math.round(side.right) : 0,
        right: detail && !phone ? Math.round(width - detail.left) : 0,
        top: Math.round(Math.max(page.getBoundingClientRect().top, top?.bottom ?? 0)),
        // A sheet pulled right up leaves some sky all the same.
        bottom: phone && sheetTop < height ? Math.round(Math.min(height * 0.6, height - sheetTop)) : 0,
      }
      setClear((before) =>
        before.left === next.left && before.top === next.top && before.right === next.right && before.bottom === next.bottom
          ? before
          : next,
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
