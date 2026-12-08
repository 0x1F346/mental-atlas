import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import CheckInForm from './CheckInForm'
import CheckInPage from './CheckInPage'

afterEach(() => vi.unstubAllGlobals())

const SAVED = {
  id: 'c1',
  at: '2026-03-02T07:30:00Z',
  mood: 4,
  energy: 2,
  sleep_hours: null,
  sleep_quality: null,
  tags: [],
  note_source_id: null,
}

/** Answer the list with `tags` and a POST with `saved`; keep what was posted. */
function stubApi(tags: string[] = [], saved: unknown = SAVED, status = 201) {
  const posted: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const json = { 'content-type': 'application/json' }
      if (request.method === 'POST') {
        posted.push(await request.json())
        const body = status === 201 ? saved : { error: { code: 'internal', message: 'Something went wrong.' } }
        return new Response(JSON.stringify(body), { status, headers: json })
      }
      return new Response(JSON.stringify({ check_ins: [], tags }), { status: 200, headers: json })
    }),
  )
  return posted
}

test('mood and energy are two taps and a save', async () => {
  const posted = stubApi()
  const onSaved = vi.fn()
  render(<CheckInForm onSaved={onSaved} />)
  const save = screen.getByRole('button', { name: 'Save check-in' })
  expect(save).toBeDisabled()
  fireEvent.click(screen.getByRole('radio', { name: 'Mood: Good, 4 of 5' }))
  expect(save).toBeDisabled()
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Low, 2 of 5' }))
  fireEvent.click(save)
  await waitFor(() => expect(onSaved).toHaveBeenCalledWith(SAVED))
  expect(posted).toEqual([{ mood: 4, energy: 2, sleep_hours: null, sleep_quality: null, tags: [], note: null }])
})

test('sleep, tags and a note go with it when given', async () => {
  const posted = stubApi(['work', 'calm'])
  render(<CheckInForm onSaved={() => {}} />)
  fireEvent.click(screen.getByRole('radio', { name: 'Mood: Okay, 3 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Okay, 3 of 5' }))
  fireEvent.change(screen.getByLabelText('Hours of sleep'), { target: { value: '6.5' } })
  fireEvent.click(screen.getByRole('radio', { name: 'Sleep quality: Poor, 2 of 5' }))
  // The owner's earlier tags are offered again; a new one is typed.
  fireEvent.click(await screen.findByRole('button', { name: 'work' }))
  expect(screen.getByRole('button', { name: 'work' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.change(screen.getByLabelText('Tags'), { target: { value: '  long   day ' } })
  fireEvent.keyDown(screen.getByLabelText('Tags'), { key: 'Enter' })
  expect(screen.getByRole('button', { name: 'long day' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.change(screen.getByLabelText(/A few words/), { target: { value: ' An invented note. ' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0]).toEqual({
    mood: 3,
    energy: 3,
    sleep_hours: 6.5,
    sleep_quality: 2,
    tags: ['work', 'long day'],
    note: 'An invented note.',
  })
})

test('a tag left in the box is kept', async () => {
  const posted = stubApi()
  render(<CheckInForm onSaved={() => {}} />)
  fireEvent.click(screen.getByRole('radio', { name: 'Mood: Okay, 3 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Okay, 3 of 5' }))
  fireEvent.change(screen.getByLabelText('Tags'), { target: { value: 'tired' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect((posted[0] as { tags: string[] }).tags).toEqual(['tired'])
})

test('a failed save says so and keeps what was entered', async () => {
  stubApi([], SAVED, 500)
  const onSaved = vi.fn()
  render(<CheckInForm onSaved={onSaved} />)
  fireEvent.click(screen.getByRole('radio', { name: 'Mood: Low, 2 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Low, 2 of 5' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the check-in')
  expect(onSaved).not.toHaveBeenCalled()
  expect(screen.getByRole('radio', { name: 'Mood: Low, 2 of 5' })).toBeChecked()
})

test('the page says it is saved, and where a note went', async () => {
  stubApi([], { ...SAVED, note_source_id: 's1' })
  render(
    <MemoryRouter>
      <CheckInPage />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('radio', { name: 'Mood: Good, 4 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Good, 4 of 5' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved.')
  expect(screen.getByRole('link', { name: 'It will wait for you in Review' })).toHaveAttribute('href', '/review')
  // Nothing counts check-ins or days (rule 17).
  expect(screen.getByRole('status').textContent).not.toMatch(/streak|in a row|\d/i)
  fireEvent.click(screen.getByRole('button', { name: 'Check in again' }))
  expect(screen.getByRole('button', { name: 'Save check-in' })).toBeDisabled()
})
