import { type RefObject, useLayoutEffect, useState } from 'react'

import type { Clear } from './types'
import { NO_CLEAR, PHONE } from './view'

/** How much of the folded panel shows above the tabs on a phone. The same number is `--peek` in phone.css. */
const PEEK = 58

/**
 * Which part of the window no panel covers, so that what is chosen comes to rest where it
 * can be seen. Panels say they are in the way with `data-clear`: `side` stands on the left
 * and `detail` on the right (both at the foot of the screen on a phone), and `top` hangs
 * from the top. While `still`, nothing is measured and the last answer stands.
 */
/**
 * Where a panel rests, whatever it is doing on its way there. Panels are fixed to the
 * window and ease in and out by a transform, which this leaves out: the view is centred
 * for where they will be, once, and not again for every frame of their coming.
 */
function resting(panel: HTMLElement | null) {
  if (!panel) return undefined
  const { offsetLeft: left, offsetTop: top, offsetWidth: width, offsetHeight: height } = panel
  return { left, top, right: left + width, bottom: top + height }
}

export function useClear(ref: RefObject<HTMLElement | null>, still = false): Clear {
  const [clear, setClear] = useState(NO_CLEAR)
  useLayoutEffect(() => {
    const page = ref.current
    // While a page lies over the atlas its panels are eased away, and the view must not follow them.
    if (still || !page || typeof ResizeObserver === 'undefined') return
    const measure = () => {
      const { innerWidth: width, innerHeight: height } = window
      const side = resting(page.querySelector<HTMLElement>('[data-clear="side"]'))
      const detail = resting(page.querySelector<HTMLElement>('[data-clear="detail"]'))
      const top = resting(page.querySelector<HTMLElement>('[data-clear="top"]'))
      // On a phone both are sheets at the foot of the screen; the taller one is what covers.
      const phone = width <= PHONE
      const tabs = document.querySelector<HTMLElement>('.tabbar')?.offsetHeight ?? 0
      const folded = page.querySelector('.map-side.folded') !== null
      const sheetTop = Math.min(side ? (folded ? height - tabs - PEEK : side.top) : height, detail?.top ?? height)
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
