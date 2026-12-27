import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import App from '../App'
import type { Journey } from '../api/client'
import { elapsed } from './SessionScreen'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
  window.history.pushState({}, '', '/')
})

const IN_SESSION: Journey = {
  id: 'j1',
  title: 'An invented weekend',
  planned_for: null,
  stage: 'in_session',
  intention: 'An invented intention.',
  setting: '',
  sitter_name: 'Invented Sitter',
  sitter_contact: '+354 555 0100',
  without_sitter: false,
  checklist: [],
  grounding_notes: 'Feet on the floor.\nThis will pass.',
  playlist_url: 'https://music.invalid/list',
  started_at: '2027-03-01T10:00:00Z',
  ended_at: null,
  follow_up: false,
  for_therapy: 0,
  entries: [],
}

const PLAN = {
  sections: {
    what_helps: ['A glass of water'],
    what_to_avoid: [],
    people: [{ name: 'Invented Friend', how_to_reach: '+354 555 0101' }],
    professionals: [],
    crisis_lines: [{ name: 'An invented line', how_to_reach: 'the number on the fridge' }],
  },
  updated_at: null,
}

interface Sent {
  method: string
  path: string
  body: unknown
}

function stub(journey: Journey = IN_SESSION) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' ? null : await request.json().catch(() => null)
      sent.push({ method: request.method, path, body })
      const answer =
        path === '/auth/me'
          ? { id: 'u1', email: 'owner@example.invalid' }
          : path === '/safety-plan'
            ? PLAN
            : request.method === 'PATCH'
              ? { ...journey, stage: 'integrating', ended_at: '2027-03-01T16:00:00Z' }
              : journey
      return new Response(JSON.stringify(answer), { status: 200, headers: json })
    }),
  )
  return sent
}

function show() {
  window.history.pushState({}, '', '/journeys/j1/session')
  return render(<App />)
}

test('the timer says hours and minutes and never runs backwards', () => {
  const began = '2027-03-01T10:00:00Z'
  expect(elapsed(began, Date.parse('2027-03-01T10:00:59Z'))).toBe('0:00')
  expect(elapsed(began, Date.parse('2027-03-01T13:07:00Z'))).toBe('3:07')
  expect(elapsed(began, Date.parse('2027-03-01T09:00:00Z'))).toBe('0:00')
})

test('in session there is one screen: the notes, the sitter, the playlist, the plan, and no way to Ljós', async () => {
  const sent = stub()
  show()
  expect(await screen.findByLabelText('Your grounding notes')).toHaveTextContent('Feet on the floor. This will pass.')
  expect(screen.getByRole('link', { name: 'Call Invented Sitter' })).toHaveAttribute('href', 'tel:+3545550100')
  expect(screen.getByRole('link', { name: 'Open the playlist' })).toHaveAttribute('href', 'https://music.invalid/list')
  expect(screen.getByRole('timer')).toBeInTheDocument()
  // No navigation, no Ljós, no question, nothing to write in.
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: /Ljós/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/\?/)
  // The intention is not on it: only what the owner wrote for this moment.
  expect(screen.queryByText('An invented intention.')).not.toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Bad Day Plan' }))
  expect(screen.getByText('A glass of water')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Call Invented Friend' })).toHaveAttribute('href', 'tel:+3545550101')
  expect(screen.getByText('An invented line: the number on the fridge')).toBeInTheDocument()
  // Nothing was asked of any conversation route.
  expect(sent.filter((request) => /conversation|companion/.test(request.path))).toEqual([])
})

test('ending takes two taps, and then the days after begin', async () => {
  const sent = stub()
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'End the session' }))
  expect(sent.filter((request) => request.method === 'PATCH')).toEqual([])
  fireEvent.click(screen.getByRole('button', { name: 'Not yet' }))
  fireEvent.click(screen.getByRole('button', { name: 'End the session' }))
  fireEvent.click(screen.getByRole('button', { name: 'Tap again to end the session' }))
  await waitFor(() =>
    expect(sent.filter((request) => request.method === 'PATCH')).toEqual([{ method: 'PATCH', path: '/journeys/j1', body: { stage: 'integrating' } }]),
  )
  await waitFor(() => expect(window.location.pathname).toBe('/journeys/j1'))
})

test('a journey that is not in session has no session screen', async () => {
  stub({ ...IN_SESSION, stage: 'ready', started_at: null })
  show()
  await waitFor(() => expect(window.location.pathname).toBe('/journeys/j1'))
})

/** A recorder that hands over a little sound when it is stopped. */
class FakeRecorder {
  state = 'inactive'
  mimeType = 'audio/webm'
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['an invented sound'], { type: 'audio/webm' }) })
    this.onstop?.()
  }
}

/** Answer the session's routes and the upload, and keep the order of what was asked. */
function recording(upload: number) {
  const asked: string[] = []
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: async () => ({ getTracks: () => [Object.assign(new EventTarget(), { stop: () => undefined })] }) },
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request | string, init?: RequestInit) => {
      const json = { 'content-type': 'application/json' }
      if (typeof request === 'string') {
        // The upload itself goes to object storage, slowly enough to be overtaken.
        await new Promise((done) => setTimeout(done, 20))
        asked.push(`${init?.method} upload`)
        return new Response(null, { status: upload })
      }
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(`${request.method} ${path}`)
      const answer =
        path === '/auth/me'
          ? { id: 'u1', email: 'owner@example.invalid' }
          : path === '/safety-plan'
            ? PLAN
            : path.endsWith('/voice-notes')
              ? { id: 's1', url: 'https://storage.invalid/put', headers: {} }
              : request.method === 'PATCH'
                ? { ...IN_SESSION, stage: 'integrating', ended_at: '2027-03-01T16:00:00Z' }
                : IN_SESSION
      return new Response(JSON.stringify(answer), { status: request.method === 'POST' ? 201 : 200, headers: json })
    }),
  )
  return asked
}

test('ending while a voice note is recording keeps the note before the session ends', async () => {
  const asked = recording(200)
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Record a voice note' }))
  expect(await screen.findByText('Recording.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'End the session' }))
  fireEvent.click(screen.getByRole('button', { name: 'Tap again to end the session' }))
  await waitFor(() => expect(window.location.pathname).toBe('/journeys/j1'))
  const changes = asked.filter((one) => !one.startsWith('GET'))
  // The recording is stopped, sent and has arrived before the session is ended.
  expect(changes).toEqual(['POST /journeys/j1/voice-notes', 'PUT upload', 'PATCH /journeys/j1'])
})

test('a voice note that could not be kept leaves the session open and says so', async () => {
  const asked = recording(500)
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Record a voice note' }))
  expect(await screen.findByText('Recording.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'End the session' }))
  fireEvent.click(screen.getByRole('button', { name: 'Tap again to end the session' }))
  expect(await screen.findByText('That one was not kept.')).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: 'End the session' })).toBeEnabled()
  expect(asked.filter((one) => one.startsWith('PATCH'))).toEqual([])
  expect(window.location.pathname).toBe('/journeys/j1/session')
  // The owner can still end it: nothing is on its way any more.
  fireEvent.click(screen.getByRole('button', { name: 'End the session' }))
  fireEvent.click(screen.getByRole('button', { name: 'Tap again to end the session' }))
  await waitFor(() => expect(asked.filter((one) => one.startsWith('PATCH'))).toEqual(['PATCH /journeys/j1']))
})
