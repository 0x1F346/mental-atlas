import { Link, useLocation } from 'react-router-dom'

import { formatTime } from '../sources/labels'
import { useAppRecording } from './context'

const SAYS = { recording: 'Recording', recorded: 'A recording waits', sending: 'Sending a recording' }

/** In the top bar while the microphone is on, or a take waits, and its page is not open.
 * On a phone it is the light and the time alone. */
export default function RecordingLight() {
  const { stage, seconds, kind } = useAppRecording()
  const { pathname } = useLocation()
  const open = pathname === '/record' || (pathname === '/journal' && kind === 'journal')
  if (open || stage === 'idle' || stage === 'asking') return null
  return (
    <Link to="/record" className="recording-light">
      <span className="journal-recording-dot" aria-hidden="true" />
      <span className="recording-light-text">{SAYS[stage]}</span>
      {stage === 'recording' && ` ${formatTime(seconds * 1000)}`}
    </Link>
  )
}
