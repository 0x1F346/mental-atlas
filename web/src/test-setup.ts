import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

import { resetFlags } from './therapy/flags'

afterEach(() => {
  cleanup()
  // The list of flags is kept once for the app: each test starts with its own.
  resetFlags()
})
