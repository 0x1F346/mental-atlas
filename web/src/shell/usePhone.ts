import { useSyncExternalStore } from 'react'

import { PHONE } from '../map/view'

const asked = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia(`(max-width: ${PHONE}px)`) : null

function watch(changed: () => void) {
  asked?.addEventListener?.('change', changed)
  return () => asked?.removeEventListener?.('change', changed)
}

/** Whether the screen is as narrow as a phone's, where the app is laid out for a thumb (D-182). */
export function usePhone(): boolean {
  return useSyncExternalStore(watch, () => asked?.matches ?? false)
}
