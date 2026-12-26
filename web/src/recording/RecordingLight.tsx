import { Link, useLocation } from 'react-router-dom'

import { formatTime } from '../sources/labels'
import { useAppRecording } from './context'

/** In the top bar while the microphone is on, or a take waits, and its page is not open. */
export default function RecordingLight() {
  const { stage, seconds } = useAppRecording()
  const { pathname } = useLocation()
  if (pathname === '/record' || (stage !== 'recording' && stage !== 'recorded')) return null
  return (
    <Link to="/record" className="recording-light">
      {stage === 'recording' && <span className="journal-recording-dot" aria-hidden="true" />}
      {stage === 'recording' ? `Recording ${formatTime(seconds * 1000)}` : 'A recording waits'}
    </Link>
  )
}
