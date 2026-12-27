import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import RecordingProvider from '../recording/RecordingProvider'
import { FakeRecorder, fakeTrack } from '../recording/testRecorder'
import Recorder, { SPOKEN_TITLE } from './Recorder'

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
        return { getTracks: () => [fakeTrack(stopTrack).track] }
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

function open() {
  render(
    <MemoryRouter initialEntries={['/journal']}>
      <RecordingProvider>
        <Routes>
          <Route path="/journal" element={<Recorder />} />
          <Route path="/journal/e9" element={<p>The entry</p>} />
        </Routes>
      </RecordingProvider>
    </MemoryRouter>,
  )
}

async function recordOne() {
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  return screen.findByRole('button', { name: 'Keep it' })
}

test('a recording is heard back before anything is sent', async () => {
  const calls = stubNetwork()
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  const stop = await screen.findByRole('button', { name: 'Stop' })
  expect(screen.getByRole('status')).toHaveTextContent('Recording')
  expect(screen.getByText('0:00')).toBeInTheDocument()
  fireEvent.click(stop)
  await screen.findByRole('button', { name: 'Keep it' })
  expect(screen.getByLabelText('Your recording')).toHaveAttribute('src', 'blob:invented')
  // The microphone is let go, and nothing has left the device.
  expect(stopTrack).toHaveBeenCalled()
  expect(calls).toEqual([])
})

test('keeping it sends it down the voice note path and makes a spoken entry', async () => {
  const calls = stubNetwork()
  open()
  fireEvent.click(await recordOne())
  expect(await screen.findByText('The entry')).toBeInTheDocument()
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
  open()
  fireEvent.click(await recordOne())
  expect(await screen.findByRole('alert')).toHaveTextContent('It is still here')
  expect(screen.getByLabelText('Your recording')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Keep it' })).toBeEnabled()
  expect(screen.queryByText('The entry')).toBeNull()
})

test('a discarded recording is gone and nothing was sent', async () => {
  const calls = stubNetwork()
  open()
  await recordOne()
  fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
  // Asked twice, and the way back keeps it.
  expect(screen.getByRole('alertdialog')).toHaveTextContent('cannot be brought back')
  fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
  expect(screen.getByLabelText('Your recording')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
  fireEvent.click(screen.getByRole('button', { name: 'Yes, let it go' }))
  expect(screen.getByRole('button', { name: 'Speak' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Your recording')).toBeNull()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:invented')
  expect(calls).toEqual([])
})

test('a refused microphone says so', async () => {
  allow = false
  stubNetwork()
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('microphone could not be used')
  expect(screen.getByRole('button', { name: 'Speak' })).toBeInTheDocument()
})

test('a browser that cannot record says so and offers no button', () => {
  vi.stubGlobal('MediaRecorder', undefined)
  open()
  expect(screen.getByText(/This browser cannot record/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Speak' })).toBeNull()
})
