import { createContext, use, useEffect, useSyncExternalStore } from 'react'

import type { Drone } from './drone'

export const DroneContext = createContext<Drone | null>(null)

const NEVER = () => () => undefined

/** The music, whether it is on, and how to turn it on or off. Null where nothing can sound. */
export function useDrone(): { playing: boolean; toggle: () => void } | null {
  const drone = use(DroneContext)
  const playing = useSyncExternalStore(drone?.subscribe ?? NEVER, () => drone?.playing ?? false)
  return drone ? { playing, toggle: drone.toggle } : null
}

/** While `quiet` is true the music makes way, so that a microphone does not hear it. */
export function useQuiet(quiet: boolean) {
  const drone = use(DroneContext)
  useEffect(() => (quiet ? drone?.makeWay() : undefined), [drone, quiet])
}
