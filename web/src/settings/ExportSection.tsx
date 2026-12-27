import { useCallback, useEffect, useState } from 'react'

import { api, ApiFailure, fileUrl, unwrap, type ExportProfile, type ExportRecord, type Schemas } from '../api/client'
import { saveFrom } from '../native/save'

const POLL_MS = 1500
const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

function standing(row: ExportRecord): string {
  if (row.status === 'queued' || row.status === 'running') return 'Being written…'
  if (row.status === 'failed') return 'Could not be written.'
  if (!row.has_file) return 'Replaced by a later export.'
  return row.bytes === null ? 'Ready.' : `Ready, ${fileSize(row.bytes)}.`
}

/** What an export holds, in a few words: everything, or a profile and the choices made for it. */
function holding(row: ExportRecord): string {
  if (row.kind === 'full') return 'Everything'
  const quotes = row.include_quotes ? 'with quotes' : 'no quotes'
  const people = row.include_people ? 'with other people' : 'no other people'
  return `${row.profile_name ?? row.profile}, ${quotes}, ${people}`
}

type Ask = Schemas['ExportIn']
/** A full export holds everything: there is nothing to choose. */
const EVERYTHING: Ask = { kind: 'full', include_quotes: false, include_people: false }

/** Export (plan v2 section 9.13): the archive of everything, or one curated profile to share. */
export default function ExportSection() {
  const [rows, setRows] = useState<ExportRecord[] | null>(null)
  const [profiles, setProfiles] = useState<ExportProfile[]>([])
  const [profile, setProfile] = useState('')
  const [quotes, setQuotes] = useState(false)
  const [people, setPeople] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)

  const load = useCallback(async () => {
    try {
      setRows(unwrap(await api.GET('/api/v1/exports')))
    } catch {
      setError('Could not load your exports.')
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/exports')
      .then((result) => !cancelled && setRows(unwrap(result)))
      .catch(() => !cancelled && setError('Could not load your exports.'))
    api
      .GET('/api/v1/export-profiles')
      .then((result) => {
        if (cancelled) return
        const offered = unwrap(result)
        setProfiles(offered)
        setProfile(offered[0]?.key ?? '')
      })
      .catch(() => !cancelled && setError('Could not load your exports.'))
    return () => {
      cancelled = true
    }
  }, [])

  // While one is being written, ask again until it is not.
  const unfinished = rows?.filter((row) => row.status === 'queued' || row.status === 'running') ?? []
  const writing = unfinished.length > 0
  const writingFull = unfinished.some((row) => row.kind === 'full')
  const writingProfile = unfinished.some((row) => row.kind === 'curated' && row.profile === profile)
  useEffect(() => {
    if (!writing) return
    const timer = setInterval(() => void load(), POLL_MS)
    return () => clearInterval(timer)
  }, [writing, load])

  async function ask(body: Ask) {
    setAsking(true)
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/exports', { body }))
      await load()
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'The export could not be started.')
    } finally {
      setAsking(false)
    }
  }

  async function download(id: string) {
    setError(null)
    try {
      // The link works for a few minutes, so it is asked for when it is wanted.
      const row = unwrap(await api.GET('/api/v1/exports/{export_id}', { params: { path: { export_id: id } } }))
      if (row.download_url) await saveFrom('mental-atlas-export.zip', fileUrl(row.download_url))
      else await load()
    } catch {
      setError('Could not fetch the file.')
    }
  }

  return (
    <section aria-labelledby="export-heading" className="settings-section">
      <h2 id="export-heading">Export</h2>
      <p className="muted">
        An export is one file that holds everything in this space: your sources and recordings, what was drawn from
        them, your conversations with Ljós, your check-ins and journal, and the record of what you changed or deleted.
        It can be restored into an empty space. Nothing in it is hidden or locked, so keep it somewhere safe.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button type="button" onClick={() => ask(EVERYTHING)} disabled={asking || writingFull}>
        {writingFull ? 'Writing the export…' : 'Export everything'}
      </button>

      {profiles.length > 0 && (
        <div className="item-form export-curated" role="group" aria-labelledby="curated-heading">
          <h3 id="curated-heading">A part of it, to share</h3>
          <p className="muted">
            A curated export holds one part of your atlas and nothing else in this space. It leaves out quotes and other
            people unless you choose them here, and it says of every item whether you stated it, your therapist named
            it, or it is a guess. It cannot be restored from.
          </p>
          <label className="field">
            <span>Part</span>
            <select value={profile} onChange={(event) => setProfile(event.target.value)}>
              {profiles.map((offered) => (
                <option key={offered.key} value={offered.key}>
                  {offered.name}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">{profiles.find((offered) => offered.key === profile)?.about}</p>
          <label className="inline">
            <input type="checkbox" checked={quotes} onChange={(event) => setQuotes(event.target.checked)} />
            Include quotes
          </label>
          <label className="inline">
            <input type="checkbox" checked={people} onChange={(event) => setPeople(event.target.checked)} />
            Include other people
          </label>
          <button
            type="button"
            onClick={() => ask({ kind: 'curated', profile, include_quotes: quotes, include_people: people })}
            disabled={asking || writingProfile || !profile}
          >
            {writingProfile ? 'Writing the export…' : 'Export this part'}
          </button>
        </div>
      )}
      {rows && rows.length > 0 && (
        <ul className="settings-list export-list" aria-label="Exports">
          {rows.map((row) => (
            <li key={row.id} className="export-row">
              <span>
                <span className="export-when">{when.format(new Date(row.requested_at))}</span>{' '}
                <span className="export-holding">{holding(row)}.</span>{' '}
                <span className="muted" role={row.status === 'failed' ? 'alert' : undefined}>
                  {standing(row)}
                </span>
              </span>
              {row.has_file && (
                <button type="button" className="quiet" onClick={() => download(row.id)}>
                  Download
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
