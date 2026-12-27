/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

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

/**
 * The phone app has no server to send headers with its page, so the page says the same of
 * itself (D-181). It runs its own scripts only, and speaks to safe addresses only: which one
 * the owner tells it. An address on this device is for trying it out.
 */
const HERE = 'http://localhost:* http://127.0.0.1:*'
const APP_POLICY = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  `connect-src 'self' https: ${HERE}`,
  `img-src 'self' data: blob: https: ${HERE}`,
  `media-src 'self' data: blob: https: ${HERE}`,
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
].join('; ')

const appPolicy: Plugin = {
  name: 'app-policy',
  transformIndexHtml: () => [
    { tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: APP_POLICY }, injectTo: 'head-prepend' },
  ],
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === 'app' ? [appPolicy] : [])],
  build: mode === 'app' ? { outDir: 'dist-app' } : {},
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
}))
