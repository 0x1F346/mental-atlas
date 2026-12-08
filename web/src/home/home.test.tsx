import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import HomePage from './HomePage'

afterEach(() => vi.unstubAllGlobals())

function stubHome(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })),
  )
}

function show() {
  render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  )
}

test('home shows Ljós in the state the API gives, a greeting and the capture button', async () => {
  stubHome(200, { ljos: { state: 'quiet', glow: 0.8 }, cards: [] })
  show()
  expect(await screen.findByRole('img', { name: 'Ljós, quiet' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Good to see you.')
  expect(screen.getByRole('link', { name: /Capture something/ })).toHaveAttribute('href', '/sources')
  expect(screen.getByRole('link', { name: 'Talk with Ljós' })).toHaveAttribute('href', '/talk')
})

test('home shows at most four cards, the capture button always among them', async () => {
  const cards = ['check_in', 'due', 'surfaced', 'due'].map((kind, i) => ({ kind, title: `Card ${i}`, href: '/atlas' }))
  stubHome(200, { ljos: { state: 'listening', glow: 0.2 }, cards })
  show()
  expect(await screen.findByRole('link', { name: 'Card 0' })).toBeInTheDocument()
  const links = within(screen.getByRole('list', { name: 'For today' })).getAllByRole('link')
  expect(links).toHaveLength(4)
  expect(links[3]).toHaveTextContent('Capture something')
})

test('home still shows Ljós and the capture button when the document cannot be read', async () => {
  stubHome(500, { error: { code: 'internal', message: 'Something went wrong.' } })
  show()
  expect(await screen.findByRole('img', { name: 'Ljós, listening' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Capture something/ })).toBeInTheDocument()
})

test('nothing on home counts visits or days', async () => {
  stubHome(200, { ljos: { state: 'listening', glow: 0.2 }, cards: [] })
  show()
  await screen.findByRole('img', { name: 'Ljós, listening' })
  expect(document.body.textContent).not.toMatch(/streak|days in a row|last visit|\d/i)
})

test('someone who has not met Ljós is offered the meeting', async () => {
  stubHome(200, { ljos: { state: 'listening', glow: 0.15, met: false }, cards: [] })
  show()
  expect(await screen.findByRole('link', { name: 'Meet Ljós' })).toHaveAttribute('href', '/talk')
  expect(screen.getByRole('heading', { level: 1 })).not.toHaveTextContent('Good to see you.')
  expect(screen.queryByRole('link', { name: 'Talk with Ljós' })).toBeNull()
})

test('the greeting comes with the home document, with what it rests on', async () => {
  const greeting = {
    kind: 'event',
    text: 'Good to see you. You told me about the audition. How did it go?',
    cited: [{ kind: 'node', id: 'n1', label: 'the audition', node_id: 'n1', status: 'stated' }],
    choice: false,
  }
  stubHome(200, { ljos: { state: 'listening', glow: 0.4, met: true }, greeting, cards: [] })
  show()
  expect(await screen.findByText(greeting.text)).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(greeting.text)
  expect(screen.getByRole('link', { name: 'the audition' })).toHaveAttribute('href', '/atlas?node=n1')
  expect(screen.getByRole('link', { name: 'Talk with Ljós' })).toHaveAttribute('href', '/talk')
})

test('after a long gap home offers the choice and says nothing of how long it was', async () => {
  const greeting = {
    kind: 'choice',
    text: 'Good to see you. Want to catch up, or pick up where we left off?',
    cited: [],
    choice: true,
  }
  stubHome(200, { ljos: { state: 'listening', glow: 0.4, met: true }, greeting, cards: [] })
  show()
  const choice = await screen.findByRole('group', { name: 'How to begin' })
  expect(within(choice).getByRole('link', { name: 'Catch up' })).toHaveAttribute('href', '/talk?opening=catch_up')
  expect(within(choice).getByRole('link', { name: 'Pick up where we left off' })).toHaveAttribute(
    'href',
    '/talk?opening=pick_up',
  )
  // The choice is the way in; there is no third button beside it.
  expect(screen.queryByRole('link', { name: 'Talk with Ljós' })).toBeNull()
  expect(document.body.textContent).not.toMatch(/\d|while|away|since/i)
})

test('home asks with the start of this device\'s day and shows the check-in card it is given', async () => {
  const card = { kind: 'check_in', title: 'How are you today?', detail: 'Mood, energy and sleep', href: '/check-in' }
  const asked: string[] = []
  const fetched = vi.fn(async (request: Request) => {
    asked.push(new URL(request.url).searchParams.get('day_start') ?? '')
    return new Response(JSON.stringify({ ljos: { state: 'listening', glow: 0.2 }, cards: [card] }), {
      status: 200,
      headers: { 'content-type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetched)
  show()
  expect(await screen.findByRole('link', { name: /How are you today\?/ })).toHaveAttribute('href', '/check-in')
  const midnight = new Date()
  midnight.setHours(0, 0, 0, 0)
  expect(asked).toEqual([midnight.toISOString()])
})
