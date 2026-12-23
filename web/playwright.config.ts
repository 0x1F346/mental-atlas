import { defineConfig } from '@playwright/test'

import { target } from './e2e/target.js'

// Runs against a scratch stack that is already up, on its own database, bucket and
// ports, with fake providers (`make e2e`, D-087). It starts nothing, and it refuses to
// run without that stack's address: the specs delete and overwrite what they find.
export default defineConfig({
  testDir: './e2e',
  // The seed user has turned the music off, so that only `music.spec.ts` makes sound (D-125).
  globalSetup: './e2e/setup.ts',
  timeout: 90_000,
  retries: 0,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: target(process.env),
    trace: 'retain-on-failure',
    // The sky holds still and is drawn far less often. A machine with no graphics
    // card, as in CI, otherwise spends most of each test drawing stars (D-120).
    contextOptions: { reducedMotion: 'reduce' },
  },
})
