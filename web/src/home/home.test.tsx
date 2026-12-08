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
