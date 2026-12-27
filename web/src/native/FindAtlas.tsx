import { type FormEvent, useState } from 'react'

import { answersAt } from '../api/client'
import Ljos from '../ljos/Ljos'
import { readAddress } from './address'
import { keep, keeping } from './keep'

/**
 * The first screen of the phone app: where the owner's atlas is (D-181). Asked once. The app
 * starts again with it, because everything it shows comes from there.
 */
export default function FindAtlas({ lost = false, onRetry }: { lost?: boolean; onRetry?: () => void }) {
  const [typed, setTyped] = useState(keeping().address?.replace(/^https:\/\//, '') ?? '')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const read = readAddress(typed)
    if (!read.ok) {
      setError(read.why)
      return
    }
    setBusy(true)
    setError(null)
    if (await answersAt(read.base)) {
      if (read.base === keeping().address && onRetry) {
        setBusy(false)
        onRetry()
        return
      }
      // A sign-in belongs to the place it was made at. It is never sent to another.
      await keep({ address: read.base, ...(read.base === keeping().address ? {} : { token: null }) })
      window.location.reload()
      return
    }
    setBusy(false)
    setError('No atlas answers there. Is your computer on, and is the address right?')
  }

  return (
    <main className="narrow door">
      <Ljos size={120} decorative glow={0.5} />
      <h1>{lost ? 'Your atlas is out of reach' : 'Where is your atlas?'}</h1>
      <p className="lede">
        {lost
          ? 'It lives on your own computer, and this phone cannot find it just now.'
          : 'Everything you add stays on your own computer. Tell this phone where to find it.'}
      </p>
      <form onSubmit={submit} className="stack">
        <label>
          Address
          <input
            type="text"
            inputMode="url"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="off"
            placeholder="my-computer.example.ts.net"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          {busy ? 'Looking…' : lost ? 'Try again' : 'Continue'}
        </button>
      </form>
    </main>
  )
}
