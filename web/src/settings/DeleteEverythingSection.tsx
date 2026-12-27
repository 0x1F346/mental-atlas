import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { ApiFailure, api, unwrap, type Job } from '../api/client'

const POLL_MS = 1500
const FAILED = 'Everything could not be deleted. Try again; nothing is half done that a second try does not finish.'

type Step = 'idle' | 'confirming' | 'deleting'

/**
 * Delete everything (plan v2 section 9.13): for good, and only with the password again. Once
 * it is done the owner is taken to the atlas, where the stars go out (D-180).
 */
export default function DeleteEverythingSection() {
  const [step, setStep] = useState<Step>('idle')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  async function erase() {
    setError(null)
    setStep('deleting')
    try {
      let job: Job = unwrap(await api.POST('/api/v1/delete-everything', { body: { password } }))
      while (job.status === 'queued' || job.status === 'running') {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS))
        job = unwrap(await api.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: job.id } } }))
      }
      if (job.status !== 'succeeded') throw new ApiFailure(job.error ?? 'failed', FAILED)
      navigate('/atlas', { state: { emptied: true } })
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : FAILED)
      setStep('confirming')
    }
  }

  return (
    <section aria-labelledby="erase-heading" className="settings-section">
      <h2 id="erase-heading">Delete everything</h2>
      <p className="muted">
        This removes everything this space holds: every source and recording, your atlas, your conversations with Ljós,
        your check-ins, your journal, your bad-day plan, and the record of what you changed. It cannot be undone. Your
        sign-in stays, to an empty space. It does not reach copies kept elsewhere: an export you downloaded, your own
        backups (which expire after 30 days), or what a provider has kept.
      </p>
      {step === 'idle' ? (
        <button type="button" className="danger" onClick={() => setStep('confirming')}>
          Delete everything…
        </button>
      ) : (
        <form
          className="item-form"
          aria-label="Confirm deleting everything"
          onSubmit={(event) => {
            event.preventDefault()
            void erase()
          }}
        >
          <p>
            This cannot be undone. If you may want any of it again, export everything first and keep the file. To go
            on, type your password.
          </p>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              disabled={step === 'deleting'}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <div className="row">
            <button type="submit" className="danger" disabled={!password || step === 'deleting'}>
              {step === 'deleting' ? 'Deleting…' : 'Delete everything for good'}
            </button>
            <button
              type="button"
              className="quiet"
              disabled={step === 'deleting'}
              onClick={() => {
                setStep('idle')
                setPassword('')
                setError(null)
              }}
            >
              Keep it
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
