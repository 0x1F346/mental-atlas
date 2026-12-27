import { type FormEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap } from '../api/client'
import { useAuth } from '../auth'
import { useItemChange } from '../map/useItemChange'

/** A first guess at a name from an address that looks like one. Only ever offered, never saved unasked. */
export function guessName(email: string): string {
  const local = email.split('@')[0] ?? ''
  const first = local.split(/[._-]/)[0] ?? ''
  if (!/^[a-z]{2,}$/i.test(first) || ['me', 'owner', 'info', 'mail', 'hello', 'admin', 'contact'].includes(first)) return ''
  return first[0]?.toUpperCase() + first.slice(1).toLowerCase()
}

/** Who the owner is to the app: their name, on their own rune, and the address they sign in with. */
export default function ProfilePage() {
  const { me, refresh } = useAuth()
  const [selfId, setSelfId] = useState<string | null>(null)
  const [missing, setMissing] = useState(false)
  const [name, setName] = useState(me?.name ?? guessName(me?.email ?? ''))
  const [saved, setSaved] = useState(false)
  const change = useItemChange()

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/profile')
      .then((result) => !cancelled && setSelfId(unwrap(result).node_id))
      .catch(() => !cancelled && setMissing(true))
    return () => {
      cancelled = true
    }
  }, [])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!selfId || !name.trim()) return
    setSaved(false)
    const applied = await change.run(() =>
      api
        .PATCH('/api/v1/{kind}/{item_id}', {
          params: { path: { kind: 'nodes', item_id: selfId } },
          body: { changes: { name: name.trim() }, confirm: false, reason: null },
        })
        .then(unwrap),
    )
    if (applied) {
      await refresh()
      setSaved(true)
    }
  }

  return (
    <main className="page settings-page">
      <h1>Profile</h1>
      <form className="profile-form" onSubmit={save}>
        <label>
          Your name
          <input
            value={name}
            maxLength={80}
            autoComplete="given-name"
            onChange={(event) => {
              setName(event.target.value)
              setSaved(false)
            }}
          />
        </label>
        <p className="muted">
          Your own rune carries it, and the people on your atlas are described by it: “{name.trim() ? `${name.trim()}’s friend` : 'Your friend'}”.
        </p>
        {(change.error || missing) && (
          <p role="alert" className="error">
            {change.error?.message ?? 'Could not load your profile.'}
          </p>
        )}
        <div className="row">
          <button type="submit" disabled={!selfId || !name.trim() || name.trim() === me?.name || change.pending}>
            {change.pending ? 'Saving…' : 'Save'}
          </button>
          {saved && <span role="status">Saved.</span>}
        </div>
      </form>
      <section className="settings-section" aria-labelledby="account-heading">
        <h2 id="account-heading">Account</h2>
        <p>
          You sign in as <strong>{me?.email}</strong>. Everything here is private to you.
        </p>
        <p className="muted">
          To take a copy of everything, or to delete it, go to <Link to="/settings">Settings</Link>.
        </p>
      </section>
    </main>
  )
}
