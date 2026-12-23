import { createContext, use, useEffect, useSyncExternalStore } from 'react'

import { keepChoice } from './choice'
import type { Drone } from './drone'

export const DroneContext = createContext<Drone | null>(null)

const NEVER = () => () => undefined

/**
 * The music, whether it is on, and how to turn it on or off. What the owner chooses is
 * kept (D-125). Null where nothing can sound.
 */
export function useDrone(): { playing: boolean; toggle: () => void } | null {
  const drone = use(DroneContext)
  const playing = useSyncExternalStore(drone?.subscribe ?? NEVER, () => drone?.playing ?? false)
  if (!drone) return null
  return {
    playing,
    toggle: () => {
      drone.toggle()
      keepChoice(drone.playing)
    },
  }
}

/** While `quiet` is true the music makes way, so that a microphone does not hear it. */
export function useQuiet(quiet: boolean) {
  const drone = use(DroneContext)
  useEffect(() => (quiet ? drone?.makeWay() : undefined), [drone, quiet])
}
