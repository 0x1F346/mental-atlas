import { request } from '@playwright/test'

import { setMusic, waitForApi } from './helpers.ts'
import { target } from './target.ts'

/**
 * Before the first spec: the seed user turns the quiet music off. It is on for an owner
 * who never chose (D-125), and a browser with no sound card would spend every other spec
 * making sound nobody hears. `music.spec.ts` tests what an owner who never chose gets.
 */
export default async function setup() {
  const api = await request.newContext({ baseURL: target(process.env) })
  await waitForApi(api)
  await setMusic(api, false)
  await api.dispose()
}
