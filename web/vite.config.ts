/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The scratch stack for browser tests runs beside the real one on other ports (D-087).
const port = Number(process.env.ATLAS_WEB_PORT ?? 5173)
const apiUrl = process.env.ATLAS_API_URL ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port,
    strictPort: true,
    proxy: { '/api': apiUrl },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    // The Ljós test reads the stylesheet's text to check that reduced motion stops him.
    css: true,
  },
})
