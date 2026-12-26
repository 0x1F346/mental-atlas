import { useLayoutEffect } from 'react'

/** How much of the room is left above something too tall to stand in the middle of it. */
const ABOVE = 0.2

/** How far down in `room` an element begins. Not measured on the screen: a page over the
 * atlas is a little smaller while it comes in, and far down a long page that is a lot. */
function topIn(room: HTMLElement, element: HTMLElement): number {
  let top = 0
  let at: Element | null = element
  while (at instanceof HTMLElement && at !== room) {
    top += at.offsetTop
    at = at.offsetParent
  }
  return top
}

/**
 * Open a page at one place in it, and keep it there while the rest of the page is still
 * arriving: what loads above it changes its height, and would push it out of sight. From
 * the owner's first own movement on the page it is theirs.
 *
 * `ids` are the places to look for, the best first. `visit` changes with each new visit.
 */
export function useOpenAt(ids: readonly string[], ready: boolean, visit: string) {
  const wanted = ids.join(' ')
  useLayoutEffect(() => {
    if (!wanted || !ready) return
    const find = () => {
      for (const id of wanted.split(' ')) {
        const found = document.getElementById(id)
        if (found) return found
      }
      return null
    }
    const room = find()?.closest<HTMLElement>('.over') ?? null
    if (!room) return
    const place = () => {
      const element = find()
      if (!element) return
      const spare = room.clientHeight - element.offsetHeight
      room.scrollTop = topIn(room, element) - (spare > 0 ? spare / 2 : room.clientHeight * ABOVE)
    }
    place()

    // Told before the page is drawn, so nothing is seen to move.
    const sizes = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(place)
    for (const part of [room, ...room.children]) sizes?.observe(part)
    const own = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const
    const letGo = () => {
      sizes?.disconnect()
      for (const name of own) document.removeEventListener(name, letGo, true)
    }
    for (const name of own) document.addEventListener(name, letGo, { capture: true, passive: true })
    return letGo
  }, [wanted, ready, visit])
}
