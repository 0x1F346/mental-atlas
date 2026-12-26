import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import TalkPage from './TalkPage'

afterEach(() => vi.unstubAllGlobals())

const AT = '2026-03-02T18:00:00Z'
const OPEN = { id: 'c1', started_at: AT, ended_at: null, state: 'listening', turn_count: 0 }

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
}

function ndjson(events: unknown[]) {
  return new Response(events.map((event) => JSON.stringify(event) + '\n').join(''), {
    status: 200,
    headers: { 'content-type': 'application/x-ndjson' },
  })
}

function turn(idx: number, role: 'owner' | 'ljos', text: string) {
  return { id: `t${idx}`, idx, role, text, created_at: AT }
}

type Handler = (request: Request) => Response | Promise<Response>

function stub(routes: Record<string, Handler>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const key = `${request.method} ${new URL(request.url).pathname.replace('/api/v1', '')}`
      calls.push(key)
      const handler = routes[key]
      if (!handler) throw new Error(`no stub for ${key}`)
      return handler(request)
    }),
  )
  return calls
}

function Where() {
  return <output data-testid="where">{useLocation().pathname}</output>
}

function show(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/talk/:conversationId?" element={<TalkPage />} />
      </Routes>
      <Where />
    </MemoryRouter>,
  )
}

test('a first message starts a conversation and shows the reply as it is written', async () => {
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met' }),
    'POST /conversations': () => json({ ...OPEN, turns: [] }, 201),
    'POST /intake/told': () => json({ offers: [] }),
    'POST /conversations/c1/turns': async (request) => {
      expect(await request.json()).toEqual({ text: 'An invented line.' })
      return ndjson([
        { type: 'owner_turn', turn: turn(0, 'owner', 'An invented line.') },
        { type: 'delta', text: 'I am ' },
        { type: 'delta', text: 'listening.' },
        { type: 'ljos_turn', turn: turn(1, 'ljos', 'I am listening.') },
      ])
    },
  })
  show('/talk')
  const box = await screen.findByLabelText('Write to Ljós')
  expect(screen.queryByRole('button', { name: 'End conversation' })).toBeNull()
  fireEvent.change(box, { target: { value: 'An invented line.' } })
  fireEvent.keyDown(box, { key: 'Enter' })

  const list = screen.getByRole('list', { name: 'Conversation' })
  // The second item is first the reply being written; wait for its words.
  await waitFor(() => {
    const items = within(list).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[1]).toHaveTextContent('I am listening.')
  })
  const [mine] = within(list).getAllByRole('listitem')
  expect(mine).toHaveTextContent('You')
  expect(mine).toHaveTextContent('An invented line.')
  expect(box).toHaveValue('')
  // The router applies the new address as a deferred update, which can land after the reply.
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/talk/c1'))
  expect(screen.getByRole('button', { name: 'End conversation' })).toBeInTheDocument()
  // Medication is away (D-130): the owner's message is not read for a dose they took.
  expect(calls).toEqual(['GET /conversations', 'GET /companion', 'POST /conversations', 'POST /conversations/c1/turns'])
})

test('opening /talk picks up the conversation that is still open', async () => {
  stub({
    'GET /conversations': () => json([{ ...OPEN, id: 'c7', turn_count: 2 }]),
    'GET /conversations/c7': () =>
      json({ ...OPEN, id: 'c7', state: 'quiet', turns: [turn(0, 'owner', 'Earlier.'), turn(1, 'ljos', 'I heard you.')] }),
  })
  show('/talk')
  expect(await screen.findByText('I heard you.')).toBeInTheDocument()
  expect(screen.getByTestId('where')).toHaveTextContent('/talk/c7')
  expect(screen.getByRole('img', { name: 'Ljós, quiet' })).toBeInTheDocument()
})

test('when the reply fails, what was written so far gives way to the stored line', async () => {
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [] }),
    'POST /conversations/c1/turns': () =>
      ndjson([
        { type: 'owner_turn', turn: turn(0, 'owner', 'Hello.') },
        { type: 'delta', text: 'Half a ' },
        { type: 'failed', code: 'model_unavailable' },
        { type: 'ljos_turn', turn: turn(1, 'ljos', 'A fixed line.') },
      ]),
  })
  show('/talk/c1')
  fireEvent.change(await screen.findByLabelText('Write to Ljós'), { target: { value: 'Hello.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  expect(await screen.findByText('A fixed line.')).toBeInTheDocument()
  expect(screen.queryByText(/Half a/)).toBeNull()
  // The fixed line does not say what went wrong, so the page does (D-160).
  expect(screen.getByText('The model could not be reached, or was busy.')).toBeInTheDocument()
})

/** A reply stream that gives `events` and then breaks, as a dropped connection does. */
function broken(events: unknown[]) {
  const lines = events.map((event) => new TextEncoder().encode(JSON.stringify(event) + '\n'))
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      const next = lines.shift()
      if (next) controller.enqueue(next)
      else controller.error(new Error('the connection dropped'))
    },
  })
  return new Response(body, { status: 200, headers: { 'content-type': 'application/x-ndjson' } })
}

test('when the reply stream breaks, the page does not say the message is still in the box', async () => {
  let sent = false
  stub({
    // What the server holds: nothing before the message, the owner's turn after it.
    'GET /conversations/c1': () => json({ ...OPEN, turns: sent ? [turn(0, 'owner', 'Hello.')] : [] }),
    'POST /conversations/c1/turns': () => {
      sent = true
      return broken([{ type: 'delta', text: 'Half a ' }])
    },
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'Hello.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Your message was kept')
  expect(alert).not.toHaveTextContent('still in the box')
  expect(box).toHaveValue('')
  // The stored turn is shown, though its event never arrived.
  expect(await screen.findByText('Hello.')).toBeInTheDocument()
  expect(screen.queryByText(/Half a/)).toBeNull()
})

test('a reply that never comes is said, and one that gave way to a newer message is not', async () => {
  let code = 'reply_failed'
  const calls = stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [] }),
    'POST /conversations/c1/turns': () =>
      ndjson([
        { type: 'owner_turn', turn: turn(0, 'owner', 'Hello.') },
        { type: 'failed', code },
      ]),
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'Hello.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  expect(await screen.findByRole('alert')).toHaveTextContent('Your message was kept')

  code = 'superseded'
  fireEvent.change(box, { target: { value: 'And more.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  await waitFor(() => expect(calls.filter((call) => call.startsWith('POST'))).toHaveLength(2))
  // Long enough for the whole of the second stream to have been read.
  await act(() => new Promise((resolve) => setTimeout(resolve, 30)))
  expect(screen.queryByRole('alert')).toBeNull()
  expect(box).toHaveValue('')
})

test('a message that is refused stays in the box', async () => {
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [] }),
    'POST /conversations/c1/turns': () =>
      json({ error: { code: 'conversation_ended', message: 'This conversation has ended.' } }, 409),
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'Still here.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  expect(await screen.findByRole('alert')).toHaveTextContent('still in the box')
  expect(box).toHaveValue('Still here.')
})

test('shift and enter make a new line instead of sending', async () => {
  const calls = stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [] }),
    'POST /conversations/c1/turns': () => ndjson([]),
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'One' } })
  // The key is left to the box, which adds the line; nothing is sent.
  expect(fireEvent.keyDown(box, { key: 'Enter', shiftKey: true })).toBe(true)
  expect(box).toHaveValue('One')
  expect(calls).toEqual(['GET /conversations/c1'])
  // A plain Enter is taken over and sends.
  expect(fireEvent.keyDown(box, { key: 'Enter' })).toBe(false)
})

test('an ended conversation is read-only and offers a new one', async () => {
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [turn(0, 'owner', 'Hello.'), turn(1, 'ljos', 'Hello.')] }),
    'POST /conversations/c1/end': () =>
      json({ ...OPEN, ended_at: AT, turns: [turn(0, 'owner', 'Hello.'), turn(1, 'ljos', 'Hello.')] }),
  })
  show('/talk/c1')
  fireEvent.click(await screen.findByRole('button', { name: 'End conversation' }))
  expect(await screen.findByText(/This conversation has ended/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Write to Ljós')).toBeNull()
  expect(screen.getByRole('link', { name: 'Start a new one' })).toHaveAttribute('href', '/talk')
})

test('a crisis reply is shown with the contacts from the plan, and Ljós goes quiet', async () => {
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [] }),
    'GET /safety-plan': () =>
      json({
        sections: { crisis_lines: [{ name: 'Invented Line', how_to_reach: '555 0102' }] },
        updated_at: AT,
      }),
    'POST /conversations/c1/turns': () =>
      ndjson([
        { type: 'owner_turn', turn: turn(0, 'owner', 'An invented hard line.') },
        {
          type: 'ljos_turn',
          state: 'quiet',
          turn: { ...turn(1, 'ljos', 'A fixed reply.'), script: 'crisis', offers_plan: true },
        },
      ]),
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'An invented hard line.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  const card = await screen.findByRole('complementary', { name: 'People and lines you wrote down' })
  expect(await within(card).findByText('Invented Line')).toBeTruthy()
  expect(within(card).getByText('555 0102')).toBeTruthy()
  expect(screen.getByRole('img', { name: /quiet/i })).toBeTruthy()
})

test('a reply that offers the plan links to it', async () => {
  stub({
    'GET /conversations/c1': () =>
      json({
        ...OPEN,
        state: 'quiet',
        turns: [
          turn(0, 'owner', 'An invented heavy line.'),
          { ...turn(1, 'ljos', 'A fixed reply.'), script: 'distress', offers_plan: true },
        ],
      }),
  })
  show('/talk/c1')
  const link = await screen.findByRole('link', { name: 'Open your bad-day plan' })
  expect(link.getAttribute('href')).toBe('/plan')
  expect(screen.queryByRole('complementary')).toBeNull()
})

test('when what he heard is waiting, the conversation links to the review window', async () => {
  stub({
    'GET /conversations/c1': () =>
      json({
        ...OPEN,
        source_id: 's1',
        review_waiting: true,
        turns: [turn(0, 'owner', 'An invented line.'), turn(1, 'ljos', 'I am listening.')],
      }),
  })
  show('/talk/c1')
  const link = await screen.findByRole('link', { name: 'See what Ljós heard' })
  expect(link.getAttribute('href')).toBe('/review/s1')
})

test('with nothing waiting there is no link to the review window', async () => {
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [turn(0, 'owner', 'An invented line.')] }),
  })
  show('/talk/c1')
  await screen.findByText('An invented line.')
  expect(screen.queryByRole('link', { name: 'See what Ljós heard' })).toBeNull()
})

test('a reply that rests on the atlas shows what it cites, each opening its evidence', async () => {
  const cited = [
    { kind: 'node', id: 'n1', label: 'going quiet', node_id: 'n1', status: 'stated' },
    { kind: 'node', id: 'n2', label: 'shame', node_id: 'n2', status: 'hypothesis' },
    { kind: 'statement', id: 's1', label: '\u201cI went quiet\u201d', node_id: null },
  ]
  stub({
    'GET /conversations/c1': () =>
      json({
        ...OPEN,
        turns: [turn(0, 'owner', 'An invented question.'), { ...turn(1, 'ljos', 'You went quiet.'), cited }],
      }),
  })
  show('/talk/c1')
  const list = await screen.findByRole('list', { name: 'What this rests on' })
  const links = within(list).getAllByRole('link')
  expect(links.map((link) => link.getAttribute('href'))).toEqual(['/atlas?node=n1', '/atlas?node=n2'])
  expect(links[1]).toHaveTextContent('shame (a guess)')
  expect(within(list).getByText('\u201cI went quiet\u201d').tagName).toBe('SPAN')
})

test('what analysis worked out is cited with its label, whatever its status', async () => {
  const cited = [
    { kind: 'derived', id: 'd1', label: 'dread, then going quiet', status: 'hypothesis', derived_type: 'pattern' },
    { kind: 'derived', id: 'd2', label: 'I will be found out', status: 'observed', derived_type: 'blind_spot' },
    { kind: 'constellation', id: 'k1', label: 'The review weeks', status: 'hypothesis', life_area: 'work' },
  ]
  stub({
    'GET /conversations/c1': () =>
      json({
        ...OPEN,
        turns: [turn(0, 'owner', 'An invented question.'), { ...turn(1, 'ljos', 'Perhaps it comes round.'), cited }],
      }),
  })
  show('/talk/c1')
  const list = await screen.findByRole('list', { name: 'What this rests on' })
  const links = within(list).getAllByRole('link')
  expect(links.map((link) => link.textContent)).toEqual([
    'Pattern: dread, then going quiet (a guess)',
    'Blind spot: I will be found out (an observation)',
    // A constellation is how the map is gathered: it says so, and opens there (D-137).
    'Constellation: The review weeks (a grouping, not something said)',
  ])
  expect(links.map((link) => link.getAttribute('href'))).toEqual([
    '/atlas/patterns',
    '/atlas/patterns',
    '/atlas?constellation=k1',
  ])
})

test('a reply that cites nothing shows no list', async () => {
  stub({
    'GET /conversations/c1': () =>
      json({ ...OPEN, turns: [turn(0, 'owner', 'A line.'), turn(1, 'ljos', 'That sounds long.')] }),
  })
  show('/talk/c1')
  await screen.findByText('That sounds long.')
  expect(screen.queryByRole('list', { name: 'What this rests on' })).toBeNull()
})

// --- The first meeting (M12-T2) ----------------------------------------------

const OPENING = 'Hello, I am Ljós. Hey, tell me about yourself!'
const HANDOVER = 'I am putting what you told me on your map now.'
const MEETING = { ...OPEN, id: 'm1', first_meeting: true }

test('someone who has not met Ljós is met by him: he speaks first', async () => {
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'new' }),
    'POST /conversations': async (request) => {
      expect(await request.json()).toEqual({ opening: 'first_meeting' })
      return json({ ...MEETING, turns: [turn(0, 'ljos', OPENING)] }, 201)
    },
  })
  show('/talk')
  expect(await screen.findByText(OPENING)).toBeInTheDocument()
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/talk/m1'))
  // Nothing has been said by the owner yet, so there is nothing to end.
  expect(screen.queryByRole('button', { name: 'End conversation' })).toBeNull()
  expect(screen.getByLabelText('Write to Ljós')).toBeInTheDocument()
  expect(calls).toEqual(['GET /conversations', 'GET /companion', 'POST /conversations'])
})

test('once they have met, opening /talk starts nothing', async () => {
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met' }),
  })
  show('/talk')
  expect(await screen.findByLabelText('Write to Ljós')).toBeInTheDocument()
  await waitFor(() => expect(calls).toEqual(['GET /conversations', 'GET /companion']))
  expect(screen.getByRole('list', { name: 'Conversation' }).children).toHaveLength(0)
})

function handedOver(more: object) {
  return {
    ...MEETING,
    ...more,
    turns: [
      turn(0, 'ljos', OPENING),
      turn(1, 'owner', 'I repair bicycles.'),
      turn(2, 'ljos', 'That sounds like good work.'),
      { ...turn(3, 'ljos', HANDOVER), handover: true },
    ],
  }
}

test('the handover leads to the review window, and from there on to the map', async () => {
  stub({ 'GET /conversations/m1': () => json(handedOver({ source_id: 's1', review_waiting: true })) })
  show('/talk/m1')
  const link = await screen.findByRole('link', { name: 'Look over what Ljós heard' })
  expect(link).toHaveAttribute('href', '/review/s1?then=atlas')
  // One way in, under his own words; not a second line below the conversation.
  expect(screen.queryByRole('link', { name: 'See what Ljós heard' })).toBeNull()
})

test('once what he heard is in the atlas, the handover leads to the map', async () => {
  stub({ 'GET /conversations/m1': () => json(handedOver({ source_id: 's1', on_map: true })) })
  show('/talk/m1')
  expect(await screen.findByRole('link', { name: 'Open your map' })).toHaveAttribute('href', '/atlas')
})

test('until the worker has read what was said, the handover says to wait', async () => {
  stub({ 'GET /conversations/m1': () => json(handedOver({ source_id: 's1' })) })
  show('/talk/m1')
  expect(await screen.findByText('It will be ready in a moment.')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Open your map' })).toBeNull()
})

test('ending the first meeting shows the line he says at its end', async () => {
  const before = { ...MEETING, turns: [turn(0, 'ljos', OPENING), turn(1, 'owner', 'I repair bicycles.')] }
  stub({
    'GET /conversations/m1': () => json(before),
    'POST /conversations/m1/end': () =>
      json({ ...before, ended_at: AT, turns: [...before.turns, { ...turn(2, 'ljos', HANDOVER), handover: true }] }),
  })
  show('/talk/m1')
  fireEvent.click(await screen.findByRole('button', { name: 'End conversation' }))
  expect(await screen.findByText(HANDOVER)).toBeInTheDocument()
  expect(screen.getByText('It will be ready in a moment.')).toBeInTheDocument()
})

// --- The return greeting (M12-T5) ---------------------------------------------

const ASKED = {
  kind: 'event',
  text: 'Good to see you. You told me about the audition. How did it go?',
  cited: [{ kind: 'node', id: 'n1', label: 'the audition', node_id: 'n1', status: 'stated' }],
  choice: false,
}

test('before anything is written the greeting is shown, and it opens the conversation it starts', async () => {
  const opened = { ...turn(0, 'ljos', ASKED.text), cited: ASKED.cited }
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met', greeting: ASKED }),
    'POST /conversations': async (request) => {
      expect(await request.json()).toEqual({ opened_from: 'talk', opening: 'greeting' })
      return json({ ...OPEN, turns: [opened] }, 201)
    },
    'POST /conversations/c1/turns': () =>
      ndjson([
        { type: 'owner_turn', turn: turn(1, 'owner', 'It went well.') },
        { type: 'ljos_turn', turn: turn(2, 'ljos', 'I am glad.') },
      ]),
  })
  show('/talk')
  expect(await screen.findByText(ASKED.text)).toBeInTheDocument()
  // Shown, not stored: nothing is created by opening the page.
  expect(calls).toEqual(['GET /conversations', 'GET /companion'])

  const box = screen.getByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: 'It went well.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  const list = screen.getByRole('list', { name: 'Conversation' })
  await waitFor(() => expect(within(list).getByText('I am glad.')).toBeInTheDocument())
  const items = Array.from(list.children)
  expect(items.map((item) => item.querySelector('p')?.textContent)).toEqual([ASKED.text, 'It went well.', 'I am glad.'])
  // His greeting is now a turn of the conversation and is shown once.
  expect(screen.getAllByText(ASKED.text)).toHaveLength(1)
})

test('the choice after a long gap opens the conversation the way the owner picked', async () => {
  const choice = { kind: 'choice', text: 'Good to see you. Want to catch up, or pick up where we left off?', cited: [], choice: true }
  const line = 'I would like to hear what has been happening. Start wherever you like.'
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met', greeting: choice }),
    'POST /conversations': async (request) => {
      expect(await request.json()).toEqual({ opened_from: 'talk', opening: 'catch_up' })
      return json({ ...OPEN, turns: [turn(0, 'ljos', line)] }, 201)
    },
  })
  show('/talk?opening=catch_up')
  expect(await screen.findByText(line)).toBeInTheDocument()
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/talk/c1'))
  expect(calls).toEqual(['GET /conversations', 'GET /companion', 'POST /conversations'])
})

test('without a pick, the choice is shown above the box', async () => {
  const choice = { kind: 'choice', text: 'Good to see you. Want to catch up, or pick up where we left off?', cited: [], choice: true }
  stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met', greeting: choice }),
  })
  show('/talk')
  const group = await screen.findByRole('group', { name: 'How to begin' })
  expect(within(group).getAllByRole('link')).toHaveLength(2)
  expect(screen.getByLabelText('Write to Ljós')).toBeInTheDocument()
})

test('the check-in control opens in the conversation and closes once saved', async () => {
  const calls = stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => json({ onboarding_stage: 'met' }),
    'GET /check-ins': () => json({ check_ins: [], tags: [] }),
    'POST /check-ins': async (request) => {
      expect(await request.json()).toMatchObject({ mood: 4, energy: 3, note: null })
      return json(
        { id: 'k1', at: AT, mood: 4, energy: 3, sleep_hours: null, sleep_quality: null, tags: [], note_source_id: null },
        201,
      )
    },
  })
  show('/talk')
  await screen.findByLabelText('Write to Ljós')
  expect(screen.queryByRole('form', { name: 'Check-in' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Check in' }))
  fireEvent.click(await screen.findByRole('radio', { name: 'Mood: Good, 4 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Okay, 3 of 5' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  expect(await screen.findByText('Checked in.')).toBeInTheDocument()
  expect(screen.queryByRole('form', { name: 'Check-in' })).toBeNull()
  // A check-in is the owner's entry: it is not a message and starts no conversation.
  expect(calls).not.toContain('POST /conversations')
  expect(screen.getByLabelText('Write to Ljós')).toBeInTheDocument()
})

test('after a low check-in the page follows him to quiet, and a cited check-in is named', async () => {
  let checkedIn = false
  const cited = [{ kind: 'check_in', id: 'k1', label: 'Your check-in', at: AT }]
  stub({
    // The server decides his state from the number entered; the page only reads it.
    'GET /conversations/c1': () =>
      json({
        ...OPEN,
        state: checkedIn ? 'quiet' : 'listening',
        turns: [turn(0, 'owner', 'Hello.'), { ...turn(1, 'ljos', 'You put your energy at two.'), cited }],
      }),
    'GET /check-ins': () => json({ check_ins: [], tags: [] }),
    'POST /check-ins': () => {
      checkedIn = true
      return json(
        { id: 'k2', at: AT, mood: 1, energy: 2, sleep_hours: null, sleep_quality: null, tags: [], note_source_id: null },
        201,
      )
    },
  })
  show('/talk/c1')
  expect(await screen.findByRole('img', { name: 'Ljós, listening' })).toBeInTheDocument()
  // The chip of a check-in names it and when it was; it opens nothing on the map.
  const chips = within(screen.getByRole('list', { name: 'What this rests on' }))
  expect(chips.getByText(/^Your check-in, /)).toBeInTheDocument()
  expect(chips.queryByRole('link')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Check in' }))
  fireEvent.click(await screen.findByRole('radio', { name: 'Mood: Very low, 1 of 5' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Energy: Low, 2 of 5' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save check-in' }))
  expect(await screen.findByRole('img', { name: 'Ljós, quiet' })).toBeInTheDocument()
})

test('a question from his queue has a Not now button, and pressing it is said back', async () => {
  const asked = { ...turn(1, 'ljos', 'Who is around you these days?'), asked: { life_area: 'love', name: 'Love', declined: false } }
  const calls = stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [turn(0, 'owner', 'An invented line.'), asked] }),
    'PUT /topics': async (request) => {
      expect(await request.json()).toEqual({
        scope: 'life_area',
        target: 'love',
        preference: 'not_now',
        origin: 'conversation',
      })
      return json({ areas: [], others: [] })
    },
  })
  show('/talk/c1')
  fireEvent.click(await screen.findByRole('button', { name: 'Not now' }))
  expect(await screen.findByText(/Noted: not now for Love\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Not now' })).toBeNull()
  expect(calls).toContain('PUT /topics')
})

test('an ordinary reply and a question already declined have no Not now button', async () => {
  const declined = { ...turn(1, 'ljos', 'Who is around you?'), asked: { life_area: 'love', name: 'Love', declined: true } }
  stub({
    'GET /conversations/c1': () =>
      json({ ...OPEN, turns: [turn(0, 'owner', 'An invented line.'), declined, turn(2, 'ljos', 'I am here.')] }),
  })
  show('/talk/c1')
  await screen.findByText('I am here.')
  expect(screen.queryByRole('button', { name: 'Not now' })).toBeNull()
  expect(screen.queryByText(/Noted: not now/)).toBeNull()
})

test('not now in the owner\'s own words is shown as noted, and the button goes', async () => {
  const asked = { ...turn(1, 'ljos', 'Who is around you these days?'), asked: { life_area: 'love', name: 'Love', declined: false } }
  stub({
    'GET /conversations/c1': () => json({ ...OPEN, turns: [turn(0, 'owner', 'An invented line.'), asked] }),
    'POST /conversations/c1/turns': () =>
      ndjson([
        { type: 'owner_turn', turn: turn(2, 'owner', 'Not now.') },
        { type: 'ljos_turn', turn: turn(3, 'ljos', 'All right.'), not_now: 'Love' },
      ]),
  })
  show('/talk/c1')
  const box = await screen.findByLabelText('Write to Ljós')
  await screen.findByRole('button', { name: 'Not now' })
  fireEvent.change(box, { target: { value: 'Not now.' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  expect(await screen.findByText(/Noted: not now for Love\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Not now' })).toBeNull()
})

test('the check-in cannot be opened until the page has loaded, so nothing moves it', async () => {
  let arrive: (response: Response) => void = () => {}
  stub({
    'GET /conversations': () => json([]),
    'GET /companion': () => new Promise<Response>((resolve) => (arrive = resolve)),
  })
  show('/talk')
  const open = await screen.findByRole('button', { name: 'Check in' })
  expect(open).toBeDisabled()
  arrive(json({ onboarding_stage: 'met', greeting: { kind: 'hello', text: 'Good to see you.', cited: [], choice: false } }))
  expect(await screen.findByText('Good to see you.')).toBeInTheDocument()
  expect(open).toBeEnabled()
})

test('the owner picks how Ljós meets them, and the conversation keeps it', async () => {
  const sent: unknown[] = []
  stub({
    'GET /conversations': () => json([{ ...OPEN, id: 'c7', turn_count: 2 }]),
    'GET /conversations/c7': () => json({ ...OPEN, id: 'c7', turns: [turn(0, 'owner', 'Earlier.'), turn(1, 'ljos', 'I heard you.')] }),
    'PUT /conversations/c7/stance': async (request) => {
      const body = (await request.json()) as { stance: string }
      sent.push(body)
      return json({ ...OPEN, id: 'c7', stance: body.stance, turns: [] })
    },
  })
  show('/talk')
  expect(await screen.findByText('I heard you.')).toBeInTheDocument()
  const picker = screen.getByLabelText('Ljós as') as HTMLSelectElement
  expect(picker.value).toBe('mirror')
  expect(screen.getByText('Reflects what you say and what your atlas holds.')).toBeInTheDocument()

  fireEvent.change(picker, { target: { value: 'challenger' } })

  expect(await screen.findByText('Tests what you say against what your atlas holds.')).toBeInTheDocument()
  await waitFor(() => expect(sent).toEqual([{ stance: 'challenger' }]))
  expect((screen.getByLabelText('Ljós as') as HTMLSelectElement).value).toBe('challenger')
})

test('an ended conversation offers no stance to pick', async () => {
  stub({
    'GET /conversations/c7': () => json({ ...OPEN, id: 'c7', ended_at: AT, stance: 'coach', turns: [turn(0, 'owner', 'Earlier.')] }),
  })
  show('/talk/c7')
  expect(await screen.findByText('Earlier.')).toBeInTheDocument()
  expect(screen.queryByLabelText('Ljós as')).toBeNull()
})
