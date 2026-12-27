import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import PlanContacts from './PlanContacts'
import PlanPage from './PlanPage'
import { phoneLink } from './number'
import Reach from './Reach'

afterEach(() => vi.unstubAllGlobals())

const EMPTY = { what_helps: [], what_to_avoid: [], people: [], professionals: [], crisis_lines: [] }
const WRITTEN = {
  ...EMPTY,
  what_helps: ['A walk by the river'],
  people: [{ name: 'Invented Friend', how_to_reach: '555 0100' }],
  crisis_lines: [{ name: 'Invented Line', how_to_reach: '555 0102' }],
}

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
}

function stub(stored: unknown, onPut?: (body: unknown) => void) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'PUT') {
        const body = await request.json()
        onPut?.(body)
        return json({ sections: body, updated_at: '2026-03-02T18:00:00Z' })
      }
      return json({ sections: stored, updated_at: null })
    }),
  )
}

function show(element: React.ReactNode) {
  render(<MemoryRouter>{element}</MemoryRouter>)
}

test('an unwritten plan opens as an empty form with no number filled in', async () => {
  stub(EMPTY)
  show(<PlanPage />)
  expect(await screen.findByText(/Write this on a good day/)).toBeTruthy()
  for (const box of screen.getAllByRole('textbox')) expect((box as HTMLTextAreaElement).value).toBe('')
  // No contact rows until the owner adds one.
  expect(screen.queryByPlaceholderText('Name')).toBeNull()
})

test('the owner writes the plan and it is shown back as written', async () => {
  let sent: unknown = null
  stub(EMPTY, (body) => (sent = body))
  show(<PlanPage />)
  fireEvent.change(await screen.findByLabelText(/What helps/), {
    target: { value: 'A walk by the river\n\n  Tea  ' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Add a line' }))
  fireEvent.change(screen.getByLabelText('Crisis and emergency lines: name 1'), {
    target: { value: 'Invented Line' },
  })
  fireEvent.change(screen.getByLabelText('Crisis and emergency lines: how to reach 1'), {
    target: { value: '555 0102' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Save plan' }))

  const lines = await screen.findByRole('region', { name: 'Crisis and emergency lines' })
  expect(within(lines).getByText('Invented Line')).toBeTruthy()
  expect(within(lines).getByText('555 0102')).toBeTruthy()
  expect(sent).toEqual({
    ...EMPTY,
    what_helps: ['A walk by the river', 'Tea'],
    crisis_lines: [{ name: 'Invented Line', how_to_reach: '555 0102' }],
  })
  expect(screen.queryByRole('button', { name: 'Save plan' })).toBeNull()
})

test('a written plan is shown plainly and can be edited', async () => {
  stub(WRITTEN)
  show(<PlanPage />)
  expect(await screen.findByText('A walk by the river')).toBeTruthy()
  expect(screen.getByText('Invented Friend')).toBeTruthy()
  // Sections with nothing in them are not drawn.
  expect(screen.queryByRole('region', { name: 'Professionals' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect((screen.getByLabelText('People I can reach: name 1') as HTMLInputElement).value).toBe('Invented Friend')
  fireEvent.click(screen.getByRole('button', { name: 'Remove Invented Friend' }))
  expect(screen.queryByLabelText('People I can reach: name 1')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByText('Invented Friend')).toBeTruthy()
})

test('the contacts card shows the people and lines the owner wrote', async () => {
  stub(WRITTEN)
  show(<PlanContacts />)
  const card = screen.getByRole('complementary', { name: 'People and lines you wrote down' })
  await waitFor(() => expect(within(card).getByText('Invented Line')).toBeTruthy())
  // Each number is one press from a call.
  expect(within(card).getByRole('link', { name: 'Call Invented Friend, 555 0100' })).toHaveAttribute('href', 'tel:5550100')
  expect(within(card).queryByText('A walk by the river')).toBeNull()
  expect(within(card).getByRole('link', { name: 'Open your bad-day plan' })).toBeTruthy()
})

test('with no contacts written the card says so and supplies no number', async () => {
  stub(EMPTY)
  show(<PlanContacts />)
  expect(await screen.findByText(/You have not written down any people or lines yet/)).toBeTruthy()
  expect(screen.getByText(/local emergency number/).textContent).not.toMatch(/\d/)
})

test.each([
  ['988', 'tel:988'],
  ['+354 555 0100, after six', 'tel:+3545550100'],
  ['weekdays 9-17; 555-0100', 'tel:5550100'],
  ['9-17', null],
  ['08.00-16.00', null],
  ['Text 555 0100', null],
  ['friend@example.com', null],
])('in "%s" only what is surely a number can be called', (text, href) => {
  expect(phoneLink(text)).toBe(href)
  const { container } = render(<Reach text={text} name="Invented Line" />)
  expect(container).toHaveTextContent(text)
  expect(container.querySelector('a')?.getAttribute('href') ?? null).toBe(href)
})
