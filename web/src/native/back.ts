// The back button and gesture of an Android phone. The app already has one way back that
// knows what is open and undoes the last step, which is Escape (D-158, D-170); this is the
// same way, for a hand without a keyboard.

/** Anything Escape would put away or step out of. */
const OPEN = [
  '.over',
  '[role="dialog"]',
  '.map-back',
  '.map-detail',
  '[aria-haspopup][aria-expanded="true"]',
  '.map-frame:not([data-depth="0"])',
].join(', ')

/** One step back. False when there is none, and the phone may put the app away. */
export function goBack(): boolean {
  if (!document.querySelector(OPEN)) return false
  // A box of words keeps its own Escape, so the hand is taken off it first.
  if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
  return true
}
