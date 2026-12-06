import { defineConfig } from '@playwright/test'

// Runs against the local development stack with fake providers: no outside call is made.
// With E2E_BASE_URL set (`make e2e-scratch`) it runs against a stack that is already up,
// on its own database, and starts nothing.
const scratch = process.env.E2E_BASE_URL

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  retries: 0,
  workers: 1,
  reporter: [['list']],
  use: { baseURL: scratch ?? 'http://localhost:5173', trace: 'retain-on-failure' },
  webServer: scratch
    ? undefined
    : {
        command: 'make -C .. dev',
        url: 'http://localhost:5173',
        reuseExistingServer: true,
        timeout: 180_000,
        env: { ATLAS_PROVIDERS: 'fake' },
      },
})
