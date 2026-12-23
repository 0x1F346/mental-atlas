import { api, unwrap, type Job } from '../api/client'
import type { Chapter } from './types'
import { finished } from './useItemChange'

/**
 * The owner's word on when some concepts were. Each is an edit of its own, logged like any
 * other. Resolves with the last job once all are applied, or with the first that was not.
 */
export async function sendChapters(placings: readonly (readonly [string, readonly Chapter[]])[]): Promise<Job> {
  const jobs: Job[] = []
  for (const [id, chapters] of placings) {
    jobs.push(
      unwrap(
        await api.PATCH('/api/v1/{kind}/{item_id}', {
          params: { path: { kind: 'nodes', item_id: id } },
          body: { changes: { chapters: [...chapters] }, confirm: false, reason: null },
        }),
      ),
    )
  }
  let last: Job | undefined
  for (const job of jobs) {
    last = await finished(job)
    if (last.status !== 'succeeded') return last
  }
  if (!last) throw new Error('Nothing to place')
  return last
}
