import { createContext, use } from 'react'

import type { Recording } from './useRecording'

export type RecordingKind = 'therapy' | 'journal' | 'other'

/** The one recording there can be, wherever it was begun. It belongs to the app and not to its page, so
 * an hour with a therapist is not lost by looking at something else (D-151). */
export interface AppRecording extends Recording {
  kind: RecordingKind | null
  setKind: (kind: RecordingKind) => void
}

export const RecordingContext = createContext<AppRecording | null>(null)

export function useAppRecording(): AppRecording {
  const recording = use(RecordingContext)
  if (!recording) throw new Error('useAppRecording is used inside RecordingProvider')
  return recording
}
