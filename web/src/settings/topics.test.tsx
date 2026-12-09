import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { Topics } from '../api/client'
import TopicsSection from './TopicsSection'

type Area = Topics['areas'][number]

afterEach(() => vi.unstubAllGlobals())

const NOTHING: Topics = {
  areas: [
    { key: 'love', name: 'Love', preference: null, until: null, origin: null },
    { key: 'family', name: 'Family', preference: 'not_now', until: null, origin: 'conversation' },
    { key: 'work', name: 'Work', preference: 'welcome', until: null, origin: 'settings' },
  ],
  others: [{ scope: 'node', target: 'n1', label: 'Dana', preference: 'never', until: null, origin: 'settings' }],
}

function stub(after: Topics, status = 200) {
  const bodies: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'PUT') {
        bodies.push(await request.json())
        const body = status === 200 ? after : { error: { code: 'unknown_topic', message: 'No.' } }
        return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
      }
      return new Response(JSON.stringify(NOTHING), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return bodies
}

test('each part of life shows what was said about it, and a choice is saved', async () => {
  const after: Topics = {
    ...NOTHING,
    areas: [{ key: 'love', name: 'Love', preference: 'never', until: null, origin: 'settings' }, ...NOTHING.areas.slice(1)],
  }
  const bodies = stub(after)
  render(<TopicsSection />)
  const love = await screen.findByLabelText('Love')
  expect(love).toHaveValue('')
  expect(screen.getByLabelText('Family')).toHaveValue('not_now')
  expect(screen.getByText('You said so in a conversation.')).toBeInTheDocument()
  expect(screen.getByLabelText('Work')).toHaveValue('welcome')

  fireEvent.change(love, { target: { value: 'never' } })
  await vi.waitFor(() => expect(screen.getByLabelText('Love')).toHaveValue('never'))
  expect(bodies).toEqual([{ scope: 'life_area', target: 'love', preference: 'never', origin: 'settings' }])
})

test('choosing no preference lifts it, and so does Lift on anything else that is set', async () => {
  const bodies = stub({ areas: NOTHING.areas, others: [] })
  render(<TopicsSection />)
  fireEvent.change(await screen.findByLabelText('Family'), { target: { value: '' } })
  await vi.waitFor(() => expect(bodies).toHaveLength(1))
  expect(bodies[0]).toEqual({ scope: 'life_area', target: 'family', preference: null, origin: 'settings' })
})

test('one concept that is off limits is named and can be lifted', async () => {
  const bodies = stub({ areas: NOTHING.areas, others: [] })
  render(<TopicsSection />)
  const row = (await screen.findByText('Dana')).closest('li') as HTMLElement
  expect(within(row).getByText('Never')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Lift: Dana' }))
  await vi.waitFor(() => expect(screen.queryByText('Dana')).toBeNull())
  expect(bodies).toEqual([{ scope: 'node', target: 'n1', preference: null, origin: 'settings' }])
})

test('a choice that could not be saved says so and changes nothing on screen', async () => {
  stub(NOTHING, 422)
  render(<TopicsSection />)
  fireEvent.change(await screen.findByLabelText('Love'), { target: { value: 'never' } })
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load or save this.')
  expect(screen.getByLabelText('Love')).toHaveValue('')
})

test('an earlier answer that arrives late does not replace the later one', async () => {
  const answers: ((response: Response) => void)[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((request: Request) => {
      if (request.method !== 'PUT') {
        return Promise.resolve(
          new Response(JSON.stringify(NOTHING), { status: 200, headers: { 'content-type': 'application/json' } }),
        )
      }
      return new Promise<Response>((resolve) => answers.push(resolve))
    }),
  )
  const reply = (areas: Topics['areas']) =>
    new Response(JSON.stringify({ areas, others: [] }), { status: 200, headers: { 'content-type': 'application/json' } })
  const [love, family, work] = NOTHING.areas as [Area, Area, Area]
  render(<TopicsSection />)
  fireEvent.change(await screen.findByLabelText('Love'), { target: { value: 'never' } })
  fireEvent.change(screen.getByLabelText('Work'), { target: { value: '' } })
  await vi.waitFor(() => expect(answers).toHaveLength(2))
  // The second request is answered first, with both changes; then the first, with one.
  answers[1]?.(reply([{ ...love, preference: 'never' }, family, { ...work, preference: null }]))
  await vi.waitFor(() => expect(screen.getByLabelText('Work')).toHaveValue(''))
  answers[0]?.(reply([{ ...love, preference: 'never' }, family, work]))
  await new Promise((done) => setTimeout(done, 20))
  expect(screen.getByLabelText('Work')).toHaveValue('')
  expect(screen.getByLabelText('Love')).toHaveValue('never')
})
