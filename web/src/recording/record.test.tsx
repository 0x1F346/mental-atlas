import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Link, MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import RecordingLight from './RecordingLight'
import RecordingProvider from './RecordingProvider'
import RecordPage from './RecordPage'
import { FakeRecorder } from './testRecorder'

const letGo = vi.fn()

beforeEach(() => {
  letGo.mockClear()
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: letGo }] })) },
  })
  URL.createObjectURL = vi.fn(() => 'blob:invented')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

/** Answers an upload, and keeps what each of the app's own routes was sent. */
function stub() {
  const sent: { path: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string) => {
      // The signed link to object storage.
      if (typeof input === 'string') return new Response(null, { status: 200 })
      const path = new URL(input.url).pathname.replace('/api/v1', '')
      sent.push({ path, body: await input.json().catch(() => null) })
      if (path !== '/sources') return Response.json({ id: path === '/journal' ? 'e9' : 's1' })
      const upload = { url: 'https://storage.invalid/put', method: 'PUT', headers: {} }
      return Response.json({ source: { id: 's1' }, upload }, { status: 201 })
    }),
  )
  return sent
}

function Arrived({ at }: { at: string }) {
  const { id } = useParams()
  return (
    <p>
      {at} {id}
    </p>
  )
}

function app() {
  render(
    <MemoryRouter initialEntries={['/record']}>
      <RecordingProvider>
        <RecordingLight />
        <Link to="/atlas">Elsewhere</Link>
        <Routes>
          <Route path="/record" element={<RecordPage />} />
          <Route path="/atlas" element={<p>The atlas</p>} />
          <Route path="/sources/:id" element={<Arrived at="source" />} />
          <Route path="/journal/:id" element={<Arrived at="entry" />} />
        </Routes>
      </RecordingProvider>
    </MemoryRouter>,
  )
}

const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

test('a therapy session waits until the therapist has agreed, and becomes a session under its name', async () => {
  const sent = stub()
  app()
  // Nothing can be recorded before it is said what it is.
  expect(screen.queryByRole('button', { name: 'Start recording' })).toBeNull()
  fireEvent.click(screen.getByRole('radio', { name: /Therapy session/ }))
  expect(screen.getByRole('button', { name: 'Start recording' })).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox', { name: 'My therapist has agreed' }))
  press('Start recording')
  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  const name = await screen.findByLabelText('Name')
  expect((name as HTMLInputElement).value).toMatch(/^Therapy session, /)
  fireEvent.change(name, { target: { value: 'An invented session' } })
  press('Keep it')
  expect(await screen.findByText('source s1')).toBeInTheDocument()
  expect(sent.map((call) => call.path)).toEqual(['/sources', '/sources/s1/complete'])
  expect(sent[0]?.body).toMatchObject({ kind: 'therapy_session', title: 'An invented session' })
})

test.each([
  ['Voice journal', 'entry e9', ['/sources', '/sources/s1/complete', '/journal']],
  ['Something else', 'source s1', ['/sources', '/sources/s1/complete']],
])('%s goes its own way', async (kind, arrived, paths) => {
  const sent = stub()
  app()
  fireEvent.click(screen.getByRole('radio', { name: new RegExp(kind) }))
  press('Start recording')
  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Keep it' }))
  expect(await screen.findByText(arrived)).toBeInTheDocument()
  expect(sent.map((call) => call.path)).toEqual(paths)
  expect(sent[0]?.body).toMatchObject({ kind: 'voice_note' })
})

test('it goes on while another page is open, and the bar at the top leads back to it', async () => {
  stub()
  app()
  fireEvent.click(screen.getByRole('radio', { name: /Something else/ }))
  press('Start recording')
  await screen.findByRole('button', { name: 'Stop' })
  // On its own page the light would say the same thing twice.
  expect(screen.queryByRole('link', { name: /Recording/ })).toBeNull()
  fireEvent.click(screen.getByRole('link', { name: 'Elsewhere' }))
  expect(screen.getByText('The atlas')).toBeInTheDocument()
  expect(letGo).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('link', { name: /^Recording 0:00/ }))
  press('Stop')
  await waitFor(() => expect(letGo).toHaveBeenCalled())
  fireEvent.click(screen.getByRole('link', { name: 'Elsewhere' }))
  expect(screen.getByRole('link', { name: 'A recording waits' })).toHaveAttribute('href', '/record')
})

test('closing the tab is asked about while there is something to lose, and not after', async () => {
  stub()
  app()
  const closing = () => {
    const event = new Event('beforeunload', { cancelable: true })
    act(() => void window.dispatchEvent(event))
    return event.defaultPrevented
  }
  expect(closing()).toBe(false)
  fireEvent.click(screen.getByRole('radio', { name: /Something else/ }))
  press('Start recording')
  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  await screen.findByRole('button', { name: 'Discard' })
  expect(closing()).toBe(true)
  press('Discard')
  press('Yes, let it go')
  expect(closing()).toBe(false)
})
