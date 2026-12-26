import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import type { Question } from '../api/client'
import QuestionsPage from './QuestionsPage'

function question(more: Partial<Question>): Question {
  return {
    id: 'q1',
    text: 'When did the dread first come?',
    source_id: 's1',
    source_title: 'Tuesday',
    source_kind: 'journal',
    occurred_at: '2026-03-02T18:00:00Z',
    concepts: [{ id: 'n1', name: 'dread', type: 'feeling', is_hypothesis: false }],
    ...more,
  }
}

function open(questions: Question[], status = 201) {
  const sent: { path: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      if (request.method === 'GET') return Response.json(questions)
      sent.push({ path, body: await request.json() })
      if (status === 409)
        return Response.json({ error: { code: 'question_closed', message: 'Already answered.' } }, { status })
      return path.endsWith('dismiss')
        ? new Response(null, { status: 204 })
        : Response.json({ source_id: 'a1' }, { status })
    }),
  )
  render(
    <MemoryRouter>
      <QuestionsPage />
    </MemoryRouter>,
  )
  return sent
}

test('a question says what it is about, and an answer is sent as written', async () => {
  const sent = open([question({}), question({ id: 'q2', text: 'Who was there?', source_id: 's2', source_title: 'Friday' })])
  const card = await screen.findByRole('article', { name: 'When did the dread first come?' })
  expect(within(card).getByRole('link', { name: 'dread' })).toHaveAttribute('href', '/atlas?node=n1')
  expect(screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)).toEqual(['Tuesday', 'Friday'])
  const answer = within(card).getByRole('button', { name: 'Answer' })
  expect(answer).toBeDisabled()
  fireEvent.change(within(card).getByLabelText('Your answer'), { target: { value: 'At school.' } })
  fireEvent.click(answer)
  expect(await within(card).findByRole('status')).toHaveTextContent('Your answer is being read')
  expect(sent).toEqual([{ path: '/questions/q1/answer', body: { text: 'At school.' } }])
  // The other one is still there to answer.
  expect(within(screen.getByRole('article', { name: 'Who was there?' })).getByRole('button', { name: 'Answer' })).toBeInTheDocument()
})

test('a question can be put away, with a reason or none', async () => {
  const sent = open([question({})])
  fireEvent.click(await screen.findByRole('button', { name: 'Not this one' }))
  fireEvent.click(screen.getByRole('button', { name: 'Put it away' }))
  expect(await screen.findByText('Put away.')).toBeInTheDocument()
  expect(sent).toEqual([{ path: '/questions/q1/dismiss', body: { reason: null } }])
})

test('an answer that did not go through stays in the box', async () => {
  open([question({})], 409)
  const box = await screen.findByLabelText('Your answer')
  fireEvent.change(box, { target: { value: 'At school.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Answer' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Already answered.')
  expect(box).toHaveValue('At school.')
})

test('with nothing to ask it says so', async () => {
  open([])
  await waitFor(() => expect(screen.getByText('There is nothing to ask right now.')).toBeInTheDocument())
})

test('an answer that was begun is there again after looking at something else', async () => {
  open([question({ id: 'q7' })])
  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'It began when' } })
  cleanup()
  const sent = open([question({ id: 'q7' })])
  expect(await screen.findByLabelText('Your answer')).toHaveValue('It began when')
  fireEvent.click(screen.getByRole('button', { name: 'Answer' }))
  await screen.findByRole('status')
  expect(sent).toHaveLength(1)
  // Once it is sent there is nothing left to come back to.
  cleanup()
  open([question({ id: 'q7' })])
  expect(await screen.findByLabelText('Your answer')).toHaveValue('')
})

test('what is only a guess says so beside its name', async () => {
  open([question({ concepts: [{ id: 'n1', name: 'fear of loss', type: 'feeling', is_hypothesis: true }] })])
  expect(await screen.findByRole('link', { name: /^fear of loss\s*\(a guess\)$/ })).toBeInTheDocument()
})
