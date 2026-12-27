import { useState } from 'react'
import type { FormEvent } from 'react'

import { ApiFailure } from '../api/client'
import { useAuth } from '../auth'
import Ljos from '../ljos/Ljos'
import { inApp } from '../native/app'
import { keep, keeping } from '../native/keep'

export default function LoginPage() {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await signIn(email, password)
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not sign in.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="narrow door">
      <Ljos size={120} decorative glow={0.5} />
      <h1>Mental Atlas</h1>
      <form onSubmit={submit} className="stack">
        <label>
          Email
          <input
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          Sign in
        </button>
      </form>
      {inApp && (
        <p className="muted door-address">
          {keeping().address?.replace(/^https?:\/\//, '')}{' '}
          <button type="button" className="linklike" onClick={() => void keep({ address: null, token: null }).then(() => window.location.reload())}>
            Change
          </button>
        </p>
      )}
    </main>
  )
}
