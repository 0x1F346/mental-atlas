import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Schemas, type Settings } from '../api/client'
import { SOURCE_KINDS } from '../api/generated/vocabulary'
import { useItemChange } from '../map/useItemChange'
import { KIND_LABELS } from '../sources/labels'
import ChaptersSection from './ChaptersSection'
import DeleteEverythingSection from './DeleteEverythingSection'
import ExportSection from './ExportSection'
import PhonesSection from './PhonesSection'
import LjosSection from './LjosSection'
import RestoreSection from './RestoreSection'
import SchedulesSection from './SchedulesSection'
import TopicsSection from './TopicsSection'

/** Review before commit per source kind, what Ljós asks about, export, and purging deleted items for good. */
export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [deleted, setDeleted] = useState<number | null>(null)
  const [failed, setFailed] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [purged, setPurged] = useState(false)
  const purge = useItemChange()

  useEffect(() => {
    let cancelled = false
    Promise.all([api.GET('/api/v1/settings'), api.GET('/api/v1/deleted')])
      .then(([settingsResult, deletedResult]) => {
        if (cancelled) return
        setSettings(unwrap(settingsResult))
        setDeleted(unwrap(deletedResult).length)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  async function save(body: Schemas['SettingsIn']) {
    setFailed(false)
    try {
      setSettings(unwrap(await api.PUT('/api/v1/settings', { body })))
    } catch {
      setFailed(true)
    }
  }

  async function purgeAll() {
    const applied = await purge.run(() =>
      api
        .POST('/api/v1/deleted/purge')
        .then(unwrap)
        .then((queued) => ({ id: queued.job_id, status: 'queued' as const, error: null })),
    )
    setConfirming(false)
    if (applied) {
      setDeleted(0)
      setPurged(true)
    }
  }

  return (
    <main className="page settings-page">
      <h1>Settings</h1>
      {failed && (
        <p role="alert" className="error">
          Could not load or save your settings.
        </p>
      )}

      <section aria-labelledby="review-heading" className="settings-section">
        <h2 id="review-heading">Review before it reaches your atlas</h2>
        <p className="muted">
          When this is on, what is drawn from a source waits for you in Review, and nothing reaches your atlas until you
          commit it. When it is off, it goes straight in, and you can still edit or delete anything afterwards.
        </p>
        <ul className="settings-list">
          {SOURCE_KINDS.map((kind) => (
            <li key={kind}>
              <label className="inline">
                <input
                  type="checkbox"
                  checked={settings?.review_modes[kind] !== 'off'}
                  disabled={!settings}
                  onChange={(event) => save({ review_modes: { [kind]: event.target.checked ? 'always' : 'off' } })}
                />
                {KIND_LABELS[kind]}
              </label>
            </li>
          ))}
        </ul>
      </section>

      <LjosSection
        chosen={settings?.companion_framework ?? null}
        onChoose={(framework) => save({ review_modes: {}, companion_framework: framework })}
      />

      <ChaptersSection />

      <TopicsSection />

      <SchedulesSection />

      <PhonesSection />

      <ExportSection />

      <RestoreSection />

      <section aria-labelledby="purge-heading" className="settings-section">
        <h2 id="purge-heading">Deleted items</h2>
        <p className="muted">
          Deleted items are kept so you can restore them from <Link to="/atlas/deleted">Deleted</Link>. Purging removes
          them for good. The record of what you changed is kept.
        </p>
        {deleted !== null && (
          <p>{deleted === 0 ? 'Nothing is deleted.' : `${deleted} deleted item${deleted === 1 ? '' : 's'}.`}</p>
        )}
        {purged && <p role="status">Purged.</p>}
        {purge.error && (
          <p role="alert" className="error">
            {purge.error.message}
          </p>
        )}
        {!confirming ? (
          <button type="button" className="danger" disabled={!deleted} onClick={() => setConfirming(true)}>
            Purge deleted items
          </button>
        ) : (
          <div className="item-form" role="group" aria-label="Confirm purge">
            <p>This cannot be undone. The deleted items will be gone for good.</p>
            <div className="row">
              <button type="button" className="danger" onClick={purgeAll} disabled={purge.pending}>
                {purge.pending ? 'Purging…' : 'Purge for good'}
              </button>
              <button type="button" className="quiet" onClick={() => setConfirming(false)} disabled={purge.pending}>
                Keep them
              </button>
            </div>
          </div>
        )}
      </section>

      <DeleteEverythingSection />
    </main>
  )
}
