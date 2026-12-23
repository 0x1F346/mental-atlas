import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

import { resetFlags } from './therapy/flags'

afterEach(() => {
  cleanup()
  // The list of flags is kept once for the app: each test starts with its own.
  resetFlags()
})

// There is nothing to draw on here, so the sky stays away and the map puts its buttons in
// place by itself, as it does in a browser without a canvas.
HTMLCanvasElement.prototype.getContext = () => null
