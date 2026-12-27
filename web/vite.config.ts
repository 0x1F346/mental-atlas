/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The scratch stack for browser tests runs beside the real one on other ports (D-087).
const port = Number(process.env.ATLAS_WEB_PORT ?? 5173)
const apiUrl = process.env.ATLAS_API_URL ?? 'http://localhost:8000'

// The page is nobody else's to frame, and tells no other site where it was (D-172). The
// microphone and the camera are the app's own.
const headers = {
  'Content-Security-Policy': "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'",
  'Permissions-Policy': 'microphone=(self), camera=(self), geolocation=(), payment=(), usb=()',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
}

export default defineConfig({
  plugins: [react()],
  server: {
    port,
    strictPort: true,
    proxy: { '/api': apiUrl },
    headers,
  },
  preview: { headers },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    // The Ljós test reads the stylesheet's text to check that reduced motion stops him.
    css: true,
  },
})
