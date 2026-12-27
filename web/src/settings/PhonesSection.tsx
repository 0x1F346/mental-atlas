import { useCallback, useEffect, useState } from 'react'

import { api, unwrap, type Schemas } from '../api/client'
import { useAuth } from '../auth'
import { inApp } from '../native/app'
import { setCover } from '../native/boot'
import { keep, keeping } from '../native/keep'
import { formatDay } from '../therapy/labels'
import { useSaving } from '../signals/useSaving'

type Device = Schemas['Device']

/** The phones that are signed in, each with a way to end that from here, and how this one is locked (D-181). */
export default function PhonesSection() {
  const { signOut } = useAuth()
  const [devices, setDevices] = useState<Device[] | null>(null)
  const [own, setOwn] = useState(keeping)
  const { busy, error, run } = useSaving()

  const load = useCallback(() => api.GET('/api/v1/auth/devices').then((result) => setDevices(unwrap(result))), [])
  useEffect(() => {
    load().catch(() => undefined)
  }, [load])

  async function change(what: { lock?: boolean; cover?: boolean }) {
    await run(() => keep(what))
    if (what.cover !== undefined) void setCover(what.cover)
    setOwn(keeping())
  }

  async function end(device: Device) {
    if (device.this_one) return signOut()
    await run(async () => {
      unwrap(await api.DELETE('/api/v1/auth/devices/{device_id}', { params: { path: { device_id: device.id } } }))
      await load()
    })
  }

  return (
    <section aria-labelledby="phones-heading" className="settings-section">
      <h2 id="phones-heading">Your phones</h2>
      <p className="muted">
        The app on a phone shows the atlas on your computer and keeps nothing of it. If a phone is lost, sign it out here
        and it can see nothing more.
      </p>
      {inApp && (
        <ul className="settings-list">
          <li>
            <label className="inline">
              <input type="checkbox" checked={own.lock} disabled={busy} onChange={(event) => void change({ lock: event.target.checked })} />
              Ask for my face, finger or code to open the app
            </label>
          </li>
          <li>
            <label className="inline">
              <input type="checkbox" checked={own.cover} disabled={busy} onChange={(event) => void change({ cover: event.target.checked })} />
              Cover the app where the phone shows all open apps
            </label>
          </li>
        </ul>
      )}
      {devices && devices.length === 0 && <p>No phone is signed in.</p>}
      {devices && devices.length > 0 && (
        <ul className="phones-list">
          {devices.map((device) => (
            <li key={device.id}>
              <span>
                {device.device}
                {device.this_one && ' (this one)'}
                <span className="muted">Signed in on {formatDay(device.added_at.slice(0, 10))}</span>
              </span>
              <button type="button" className="quiet small" disabled={busy} aria-label={`Sign out ${device.device}`} onClick={() => void end(device)}>
                Sign out
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  )
}
