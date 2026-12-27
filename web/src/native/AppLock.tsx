import { App } from '@capacitor/app'
import { BiometricAuth } from '@aparajita/capacitor-biometric-auth'
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

import Ljos from '../ljos/Ljos'
import { inApp } from './app'
import { keeping } from './keep'

/** Away for less than this, as to look something up, the app does not ask again. */
export const AWAY_MS = 60_000

/** Whether the phone has a lock of its own to ask with. Without one there is nothing to ask. */
async function canAsk(): Promise<boolean> {
  const { isAvailable, deviceIsSecure } = await BiometricAuth.checkBiometry()
  return isAvailable || deviceIsSecure
}

/**
 * The app is as private as what it holds: on a phone it opens with the owner's face, finger
 * or the phone's own code (D-181). Nothing is asked of the atlas before that, and when it
 * locks again what was open stays underneath, covered and out of reach. A recording goes on.
 */
export default function AppLock({ children }: { children: ReactNode }) {
  const [locked, setLocked] = useState(() => inApp && keeping().lock)
  const [opened, setOpened] = useState(!locked)
  const [failed, setFailed] = useState(false)
  const asking = useRef(false)

  const ask = useCallback(async () => {
    if (asking.current) return
    asking.current = true
    setFailed(false)
    try {
      if (await canAsk()) {
        await BiometricAuth.authenticate({
          reason: 'Open your atlas',
          androidTitle: 'Open your atlas',
          cancelTitle: 'Cancel',
          allowDeviceCredential: true,
          iosFallbackTitle: 'Use passcode',
          androidConfirmationRequired: false,
        })
      }
      setLocked(false)
      setOpened(true)
    } catch {
      setFailed(true)
    } finally {
      asking.current = false
    }
  }, [])

  useEffect(() => {
    if (!inApp) return
    let left: number | null = null
    const listening = App.addListener('appStateChange', ({ isActive }) => {
      // The question itself takes the app away for a moment.
      if (asking.current) return
      if (!isActive) left = Date.now()
      else if (left !== null) {
        const long = Date.now() - left >= AWAY_MS
        left = null
        if (long && keeping().lock) setLocked(true)
      }
    })
    return () => void listening.then((listener) => listener.remove())
  }, [])

  useEffect(() => {
    // Asked once each time it locks. After a no, the owner asks again themselves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (locked) void ask()
  }, [locked, ask])

  return (
    <>
      {opened && (
        <div className="unlocked" inert={locked}>
          {children}
        </div>
      )}
      {locked && (
        <main className="app-lock" aria-label="Locked">
          <Ljos size={132} decorative glow={0.6} />
          <h1>Mental Atlas</h1>
          {failed && (
            <>
              <p role="alert">Your atlas is locked.</p>
              <button type="button" onClick={() => void ask()}>
                Unlock
              </button>
            </>
          )}
        </main>
      )}
    </>
  )
}
