import { keepAsJournal } from '../recording/keep'
import RecordingControls from '../recording/RecordingControls'
import { useRecording } from '../recording/useRecording'

/** The title its source takes; the owner can change it on the source's page. */
export const SPOKEN_TITLE = 'Spoken journal entry'

/** Speak an entry on the journal's own page (plan v2 section 9.3). */
export default function Recorder({ onKept }: { onKept: (entryId: string) => void }) {
  const recording = useRecording()
  return (
    <RecordingControls
      recording={recording}
      label="Speak an entry"
      startLabel="Speak"
      onKeep={async (take) => onKept(await keepAsJournal(take, SPOKEN_TITLE))}
    />
  )
}
