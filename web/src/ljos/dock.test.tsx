import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import css from '../index.css?raw'
import LjosDock from './LjosDock'

afterEach(() => vi.unstubAllGlobals())

const OPEN = { id: 'c7', state: 'listening', stance: 'mirror', ended_at: null, review_waiting: false, on_map: false }

function stub() {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(`${request.method} ${path}`)
      const body =
        path === '/conversations'
            ? [OPEN]
            : path === '/conversations/c7'
              ? { ...OPEN, turns: [
                  { id: 't0', role: 'owner', text: 'An invented line.', cited: [] },
                  { id: 't1', role: 'ljos', text: 'I heard you.', cited: [] },
                ] }
              : {}
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

function Dock({ met = true }: { met?: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <MemoryRouter initialEntries={['/atlas']}>
      <LjosDock home={{ ljos: { state: 'curious', glow: 0.6, met }, cards: [] }} open={open} onOpen={setOpen} />
    </MemoryRouter>
  )
}

test('Ljós waits in the corner with a bubble that says he can be talked to', () => {
  stub()
  render(<Dock />)
  const dock = screen.getByRole('button', { name: 'Talk with Ljós' })
  expect(dock).toHaveTextContent('…')
  expect(dock).toHaveAttribute('aria-expanded', 'false')
  // He is in the state the API gives.
  expect(dock.querySelector('.ljos')).toHaveAttribute('data-state', 'curious')
  // Pointing at him shows that he can be pressed.
  expect(css).toMatch(/\.ljos-dock:hover \.ljos,\s*\.ljos-dock:focus-visible \.ljos \{\s*transform:/)
})

test('someone who has not met him is asked to', () => {
  stub()
  render(<Dock met={false} />)
  expect(screen.getByRole('button', { name: 'Meet Ljós' })).toHaveTextContent('Shall we meet?')
})

test('pressing him opens the conversation in a window with its own ground, and Escape puts it away', async () => {
  const asked = stub()
  render(<Dock />)
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  const pane = screen.getByRole('dialog', { name: 'Conversation with Ljós' })
  // The open conversation is picked up in place: the page under it keeps its address.
  expect(await screen.findByText('I heard you.')).toBeInTheDocument()
  expect(asked).toContain('GET /conversations/c7')
  expect(pane).toContainElement(screen.getByRole('heading', { level: 2, name: 'Ljós' }))
  expect(screen.getByRole('link', { name: 'Open the conversation on its own page' })).toHaveAttribute('href', '/talk/c7')
  // A solid ground behind the words, not the sky.
  expect(css).toMatch(/\.ljos-window \{[^}]*background: #[0-9a-f]{6};/)

  const box = screen.getByLabelText('Write to Ljós')
  box.focus()
  fireEvent.keyDown(box, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('button', { name: 'Talk with Ljós' })).toBeInTheDocument()
})

test('Escape puts the window away before anything under it, wherever the keyboard is', async () => {
  stub()
  const under = vi.fn()
  const listen = (event: KeyboardEvent) => !event.defaultPrevented && under()
  document.addEventListener('keydown', listen)
  render(
    <>
      <Dock />
      <div className="nav-menu">
        <button type="button" aria-expanded="true">
          A menu
        </button>
      </div>
      <div role="dialog" aria-label="Another window">
        <button type="button">In it</button>
      </div>
      <input type="search" aria-label="Elsewhere" />
    </>,
  )
  const talk = () => screen.queryByRole('dialog', { name: 'Conversation with Ljós' })
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  await screen.findByText('I heard you.')
  // These have an Escape of their own.
  for (const other of [screen.getByText('A menu'), screen.getByText('In it'), screen.getByLabelText('Elsewhere')]) {
    fireEvent.keyDown(other, { key: 'Escape' })
    expect(talk()).toBeInTheDocument()
  }
  under.mockClear()
  // After a click on the sky the keyboard is nowhere in particular.
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(talk()).toBeNull()
  expect(under).not.toHaveBeenCalled()
  // The next one is the page's again.
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(under).toHaveBeenCalledOnce()
  document.removeEventListener('keydown', listen)
})

test('the window can be put away with its own button', async () => {
  stub()
  render(<Dock />)
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  await screen.findByText('I heard you.')
  fireEvent.click(screen.getByRole('button', { name: 'Put the conversation away' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('Escape in the search closes the search and leaves the window open', async () => {
  stub()
  render(<Dock />)
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  await screen.findByText('I heard you.')
  fireEvent.click(screen.getByRole('button', { name: 'Search this conversation' }))
  fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Escape' })
  expect(screen.queryByRole('searchbox')).toBeNull()
  expect(screen.getByRole('dialog', { name: 'Conversation with Ljós' })).toBeInTheDocument()
})

test('the cross is the last of the three buttons: it ends the conversation and closes the window', async () => {
  const asked = stub()
  render(<Dock />)
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  await screen.findByText('I heard you.')
  const open = screen.getByRole('link', { name: 'Open the conversation on its own page' })
  const away = screen.getByRole('button', { name: 'Put the conversation away' })
  const end = screen.getByRole('button', { name: 'End conversation' })
  expect(open.compareDocumentPosition(away)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(away.compareDocumentPosition(end)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  fireEvent.click(end)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(asked).toContain('POST /conversations/c7/end')
})
