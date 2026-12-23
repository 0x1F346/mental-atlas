import { useState } from 'react'

import { ApiFailure, api, unwrap, type Job } from '../api/client'

const POLL_MS = 400
const POLL_LIMIT = 75

/** The owner's change is checked by the API, then applied by the worker: wait for it. */
export async function finished(job: Job): Promise<Job> {
  let current = job
  for (let i = 0; i < POLL_LIMIT && (current.status === 'queued' || current.status === 'running'); i++) {
    await new Promise((resolve) => setTimeout(resolve, POLL_MS))
    current = unwrap(await api.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: job.id } } }))
  }
  return current
}

export interface ItemChange {
  pending: boolean
  error: ApiFailure | null
  /** Send a change; resolves true once the worker has applied it. */
  run: (send: () => Promise<Job>) => Promise<boolean>
  clear: () => void
}

export function useItemChange(): ItemChange {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiFailure | null>(null)

  async function run(send: () => Promise<Job>): Promise<boolean> {
    setPending(true)
    setError(null)
    try {
      const job = await finished(await send())
      if (job.status === 'queued' || job.status === 'running') {
        // Slow is not failed: the worker is busy and will still apply the change.
        setError(
          new ApiFailure(
            'still_applying',
            'This is taking longer than usual. The change is queued and will be applied; reload in a moment to see it.',
          ),
        )
        return false
      }
      if (job.status !== 'succeeded') {
        setError(new ApiFailure(job.error ?? 'not_applied', 'The change could not be applied. Try again.'))
        return false
      }
      return true
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure : new ApiFailure('request_failed', 'The request failed.'))
      return false
    } finally {
      setPending(false)
    }
  }

  return { pending, error, run, clear: () => setError(null) }
}
