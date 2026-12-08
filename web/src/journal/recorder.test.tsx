import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import Recorder, { SPOKEN_TITLE } from './Recorder'

/** A stand-in for the browser's recorder: it "records" a few invented bytes. */
class FakeRecorder {
  static isTypeSupported = (type: string) => type === 'audio/webm;codecs=opus'
  state = 'inactive'
  mimeType: string
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  constructor(_stream: unknown, options?: { mimeType?: string }) {
    this.mimeType = options?.mimeType ?? ''
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['invented sound'], { type: this.mimeType }) })
    this.onstop?.()
  }
}

const stopTrack = vi.fn()
let allow = true

type Call = { method: string; url: string; body: unknown }

function stubNetwork(failUpload = false) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      const json = { 'content-type': 'application/json' }
      if (typeof input === 'string') {
        // The signed link to object storage.
        calls.push({ method: init?.method ?? 'GET', url: input, body: init?.body })
        return new Response(null, { status: failUpload ? 500 : 200 })
      }
      const path = new URL(input.url).pathname.replace('/api/v1', '')
      const body = await input.json().catch(() => null)
      calls.push({ method: input.method, url: path, body })
      if (path === '/sources')
        return new Response(
          JSON.stringify({
            source: { id: 's1' },
            upload: { url: 'https://storage.invalid/put', method: 'PUT', headers: { 'Content-Type': 'audio/webm' } },
          }),
          { status: 201, headers: json },
        )
      if (path === '/sources/s1/complete') return new Response(JSON.stringify({ id: 's1' }), { headers: json })
      return new Response(JSON.stringify({ id: 'e9' }), { status: 201, headers: json })
    }),
  )
  return calls
}

beforeEach(() => {
  allow = true
  stopTrack.mockClear()
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: vi.fn(async () => {
        if (!allow) throw new Error('denied')
        return { getTracks: () => [{ stop: stopTrack }] }
      }),
    },
  })
  URL.createObjectURL = vi.fn(() => 'blob:invented')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

async function recordOne() {
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  return screen.findByRole('button', { name: 'Keep it' })
}

test('a recording is heard back before anything is sent', async () => {
  const calls = stubNetwork()
  render(<Recorder onKept={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  const stop = await screen.findByRole('button', { name: 'Stop' })
  expect(screen.getByRole('status')).toHaveTextContent('Recording 0:00')
  fireEvent.click(stop)
  await screen.findByRole('button', { name: 'Keep it' })
  expect(screen.getByLabelText('Your recording')).toHaveAttribute('src', 'blob:invented')
  // The microphone is let go, and nothing has left the device.
  expect(stopTrack).toHaveBeenCalled()
  expect(calls).toEqual([])
})

test('keeping it sends it down the voice note path and makes a spoken entry', async () => {
  const calls = stubNetwork()
  const onKept = vi.fn()
  render(<Recorder onKept={onKept} />)
  fireEvent.click(await recordOne())
  await waitFor(() => expect(onKept).toHaveBeenCalledWith('e9'))
  expect(calls.map((call) => `${call.method} ${call.url}`)).toEqual([
    'POST /sources',
    'PUT https://storage.invalid/put',
    'POST /sources/s1/complete',
    'POST /journal',
  ])
  expect(calls[0]?.body).toMatchObject({ kind: 'voice_note', title: SPOKEN_TITLE, content_type: 'audio/webm' })
  expect(calls[1]?.body).toBeInstanceOf(Blob)
  expect(calls[3]?.body).toEqual({ way: 'spoken', body: '', source_id: 's1' })
})

test('a recording that cannot be sent is still there to try again', async () => {
  stubNetwork(true)
  const onKept = vi.fn()
  render(<Recorder onKept={onKept} />)
  fireEvent.click(await recordOne())
  expect(await screen.findByRole('alert')).toHaveTextContent('It is still here')
  expect(screen.getByLabelText('Your recording')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Keep it' })).toBeEnabled()
  expect(onKept).not.toHaveBeenCalled()
})

test('a discarded recording is gone and nothing was sent', async () => {
  const calls = stubNetwork()
  render(<Recorder onKept={() => {}} />)
  await recordOne()
  fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.getByRole('button', { name: 'Speak' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Your recording')).toBeNull()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:invented')
  expect(calls).toEqual([])
})

test('a refused microphone says so', async () => {
  allow = false
  stubNetwork()
  render(<Recorder onKept={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('microphone could not be used')
  expect(screen.getByRole('button', { name: 'Speak' })).toBeInTheDocument()
})

test('a browser that cannot record says so and offers no button', () => {
  vi.stubGlobal('MediaRecorder', undefined)
  render(<Recorder onKept={() => {}} />)
  expect(screen.getByText(/This browser cannot record/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Speak' })).toBeNull()
})
