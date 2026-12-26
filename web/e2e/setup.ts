import { request } from '@playwright/test'

import { ALL_HINTS, setSettings, waitForApi } from './helpers.ts'
import { target } from './target.ts'

/**
 * Before the first spec: the seed user turns the quiet music off. It is on for an owner
 * who never chose (D-125), and a browser with no sound card would spend every other spec
 * making sound nobody hears. `music.spec.ts` tests what an owner who never chose gets.
 * The hints are put away too: `teach.spec.ts` brings them back (D-153).
 */
export default async function setup() {
  const api = await request.newContext({ baseURL: target(process.env) })
  await waitForApi(api)
  await setSettings(api, { music: false, hints_seen: ALL_HINTS })
  await api.dispose()
}
