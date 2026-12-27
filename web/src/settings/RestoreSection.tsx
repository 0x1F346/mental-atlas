import { useRef, useState } from 'react'

import { api, ApiFailure, fileUrl, unwrap, type Job } from '../api/client'

const POLL_MS = 1500

/** What a refusal means, for the codes a restore can end with. Anything else: the last line. */
const WHY: Record<string, string> = {
  not_empty: 'This space already holds something. An export is restored into an empty one.',
  not_an_archive: 'This file is not an export of Mental Atlas.',
  archive_not_full: 'This file is a curated export. Only an export of everything can be restored.',
  archive_format_unknown: 'This export was written by a newer version, and this one cannot read it.',
  schema_mismatch: 'This export was written by a different version, and this one cannot restore it.',
  vocabulary_mismatch: 'This export was written by a different version, and this one cannot restore it.',
  archive_incomplete: 'This export is incomplete or was changed. Nothing was restored.',
  archive_conflicts: 'What this export holds is already in this database. Nothing was restored.',
  upload_missing: 'The file did not arrive. Nothing was restored.',
}
const FALLBACK = 'The export could not be restored. Nothing was changed.'

type Step = 'idle' | 'sending' | 'restoring' | 'done'

/** Restore (plan v2 section 9.13): put an export back into a space that holds nothing. */
export default function RestoreSection() {
  const [file, setFile] = useState<File | null>(null)
  const [step, setStep] = useState<Step>('idle')
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)

  async function restore() {
    if (!file) return
    setError(null)
    setStep('sending')
    try {
      const begun = unwrap(await api.POST('/api/v1/imports'))
      const { upload } = begun
      const put = await fetch(fileUrl(upload.url), { method: upload.method, headers: upload.headers, body: file })
      if (!put.ok) throw new ApiFailure('upload_failed', 'The file could not be sent. Nothing was restored.')
      let job: Job = unwrap(
        await api.POST('/api/v1/imports/{import_id}/complete', { params: { path: { import_id: begun.id } } }),
      )
      setStep('restoring')
      // A large export takes as long as it takes: keep asking until the worker is done.
      while (job.status === 'queued' || job.status === 'running') {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS))
        job = unwrap(await api.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: job.id } } }))
      }
      if (job.status !== 'succeeded') throw new ApiFailure(job.error ?? 'failed', WHY[job.error ?? ''] ?? FALLBACK)
      setStep('done')
      setFile(null)
      if (input.current) input.current.value = ''
    } catch (failure) {
      setError(failure instanceof ApiFailure ? (WHY[failure.code] ?? failure.message) : FALLBACK)
      setStep('idle')
    }
  }

  const busy = step === 'sending' || step === 'restoring'
  return (
    <section aria-labelledby="restore-heading" className="settings-section">
      <h2 id="restore-heading">Restore from an export</h2>
      <p className="muted">
        An export of everything can be put back into a space that holds nothing yet: a new one, or this one after
        everything in it has been deleted. It comes back as it was. Nothing is sent to any provider.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {step === 'done' && <p role="status">Restored. Everything from the export is here.</p>}
      <div className="row">
        <label className="inline">
          <span>Export file</span>
          <input
            ref={input}
            type="file"
            accept=".zip,application/zip"
            disabled={busy}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null)
              setStep('idle')
              setError(null)
            }}
          />
        </label>
        <button type="button" onClick={restore} disabled={!file || busy}>
          {step === 'sending' ? 'Sending the file…' : step === 'restoring' ? 'Restoring…' : 'Restore'}
        </button>
      </div>
    </section>
  )
}
