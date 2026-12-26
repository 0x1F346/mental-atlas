import { type ReactNode, useMemo, useState } from 'react'

import { RecordingContext, type RecordingKind } from './context'
import { useRecording } from './useRecording'

/** Holds the recording made from the Add sheet while the owner moves about the app. */
export default function RecordingProvider({ children }: { children: ReactNode }) {
  const recording = useRecording()
  const [kind, setKind] = useState<RecordingKind | null>(null)
  const value = useMemo(() => ({ ...recording, kind, setKind }), [recording, kind])
  return <RecordingContext value={value}>{children}</RecordingContext>
}
