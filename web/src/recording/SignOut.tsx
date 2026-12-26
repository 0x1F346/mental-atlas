import { useAuth } from '../auth'
import { useAppRecording } from './context'

/** Signing out ends a recording with everything else, so it asks first when there is one. */
export default function SignOut() {
  const { signOut } = useAuth()
  const { stage } = useAppRecording()

  function leave() {
    if (stage !== 'idle' && !window.confirm('A recording is not kept yet, and signing out loses it. Sign out anyway?')) return
    void signOut()
  }

  return (
    <button type="button" className="quiet small" onClick={leave}>
      Sign out
    </button>
  )
}
