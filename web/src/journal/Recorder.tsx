import { Link } from 'react-router-dom'

import { useAppRecording } from '../recording/context'
import { keepAsJournal } from '../recording/keep'
import RecordingControls from '../recording/RecordingControls'

/** The title its source takes; the owner can change it on the source's page. */
export const SPOKEN_TITLE = 'Spoken journal entry'

/**
 * Speak an entry on the journal's own page (plan v2 section 9.3). It is the app's one
 * recording, so it is not lost when the page is put away (D-155).
 */
export default function Recorder() {
  const recording = useAppRecording()
  if (recording.stage !== 'idle' && recording.kind !== 'journal') {
    return (
      <p className="muted">
        Something else is being recorded, or waits to be kept. <Link to="/record">Open it</Link>
      </p>
    )
  }
  async function start() {
    recording.setKind('journal')
    await recording.start()
  }
  return (
    <RecordingControls
      recording={{ ...recording, start }}
      label="Speak an entry"
      startLabel="Speak"
      send={async (take) => `/journal/${await keepAsJournal(take, SPOKEN_TITLE)}`}
    />
  )
}
