import { createContext, use, useEffect, useLayoutEffect, useRef } from 'react'

/**
 * Asked before the page is left by its cross, by Escape or by a press beside it. It calls
 * `leave` when the page may go: at once, or once the owner has chosen.
 */
export type Guard = (leave: () => void) => void

/** Where a page laid over the atlas says that it wants to be asked first (D-174). */
export const GuardContext = createContext<((guard: Guard | null) => void) | null>(null)

export function useLeaveGuard(guard: Guard) {
  const register = use(GuardContext)
  const latest = useRef(guard)
  useLayoutEffect(() => {
    latest.current = guard
  })
  useEffect(() => {
    register?.((leave) => latest.current(leave))
    return () => register?.(null)
  }, [register])
}
