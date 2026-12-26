import { createContext, use } from 'react'

import type { Schemas } from '../api/client'

/** Something in the atlas the owner asks Ljós about from its card (D-149). */
export type Subject = Schemas['AboutIn'] & { name: string }

/** Opens the conversation in the corner on a subject. None where he is not in the corner. */
export const AskContext = createContext<((subject: Subject) => void) | null>(null)

export function useAsk(): ((subject: Subject) => void) | null {
  return use(AskContext)
}
