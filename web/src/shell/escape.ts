import { type RefObject, useEffect, useRef } from 'react'

/** Inputs that hold no words: Escape is not theirs to keep. */
const NOT_WORDS = new Set(['radio', 'checkbox', 'button', 'submit', 'reset', 'range', 'file', 'color'])

/** Whether a list to choose from is open: Escape closes that and nothing under it. */
export function listOpen(): boolean {
  try {
    return document.querySelector('select:open') !== null
  } catch {
    // A browser that cannot say so draws the open list itself, and keeps the key.
    return false
  }
}

/** Whether Escape, pressed here, belongs to what it was pressed in: a box of words, or a window of its own. */
export function keepsEscape(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false
  if (listOpen()) return true
  if (target.closest('textarea, select, [role="dialog"], [role="alertdialog"], [contenteditable="true"]')) return true
  return target instanceof HTMLInputElement && !NOT_WORDS.has(target.type)
}

/**
 * While something is `open`, Escape closes it and goes no further (D-167). It answers only
 * to a key pressed in the same page, or nowhere in particular, and never from under a page
 * that lies over it.
 */
export function useEscape(root: RefObject<HTMLElement | null>, open: boolean, close: () => void) {
  const latest = useRef(close)
  useEffect(() => {
    latest.current = close
  })
  useEffect(() => {
    if (!open) return
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || listOpen() || !root.current || root.current.closest('[inert]')) return
      const page = root.current.closest('main') ?? root.current
      const target = event.target as Node | null
      if (target instanceof Element && target !== document.body && !page.contains(target)) return
      event.preventDefault()
      event.stopPropagation()
      latest.current()
    }
    document.addEventListener('keydown', onKey, true)
    return () => document.removeEventListener('keydown', onKey, true)
  }, [open, root])
}
