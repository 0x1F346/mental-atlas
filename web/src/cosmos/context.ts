import { createContext, use } from 'react'

import type { SkyEngine } from './engine'

export const SkyContext = createContext<SkyEngine | null>(null)

/** The sky behind the app, or null where there is none, as in most tests. */
export function useSky(): SkyEngine | null {
  return use(SkyContext)
}
