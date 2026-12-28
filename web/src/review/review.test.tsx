import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { ReviewChange, ReviewConcept, ReviewWindow } from '../api/client'
import { sentence } from './ChangeCard'
import FeedbackReport from './FeedbackReport'
import QualityPage from './QualityPage'
import ReviewPage from './ReviewPage'

const HYPOTHESIS = 'Hypothesis: nobody has said this directly.'
const DECIDED = { verdict: 'approved' as const, reason: null, edited: null, as_new: false, carried: false, decided_at: '2026-12-05T10:00:00Z' }

function concept(name: string, more: Partial<ReviewConcept> = {}): ReviewConcept {
  return {
    key: `node:${name}`,
    node_id: name,
    type: 'feeling',
    name,
    description: '',
    kind: null,
    attributes: {},
    aliases: [],
    life_area: 'work',
    status: 'stated',
    status_line: 'Stated: you have said this yourself.',
    is_hypothesis: false,
    is_new: true,
    joins: null,
    quotes: [
      { statement_key: 'statement:s1', quote: 'An invented quote.', speaker_role: 'self', stance: 'supports', basis: 'explicit', left_out: false },
    ],
    folded: [],
    needed_by: [],
    decision: null, note: null,
    removed_on: null,
    ...more,
  }
}

function windowDoc(more: Partial<ReviewWindow> = {}): ReviewWindow {
  return {
    source: {
      id: 'src',
      kind: 'journal',
      title: 'Invented journal',
      bulk: false,
      occurred_at: '2026-01-05T09:00:00Z',
      status: 'needs_review',
      language: null,
      created_at: '2026-01-05T09:00:00Z',
      duration_ms: null,
      audio_media_id: null,
      stages: [],
    },
    run_id: 'run',
    concepts: [
      concept('dread', { needed_by: ['edge:LED_TO|dread|quiet|'] }),
      concept('shame', {
        status: 'hypothesis',
        status_line: HYPOTHESIS,
        is_hypothesis: true,
        is_new: false,
        joins: { key: null, node_id: 'shame', type: 'feeling', name: 'shame' },
        removed_on: '2026-12-03T10:00:00Z',
      }),
    ],
    unsorted: [],
    relationships: [],
    statements: [],
    changes: [],
    unmatched: [],
    total: 2,
    decided: 0,
    can_commit: false,
    ...more,
  }
}

function stub(responses: (request: Request) => unknown) {
  const calls: Request[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      calls.push(request.clone())
      return new Response(JSON.stringify(responses(request)), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return calls
}

function Where() {
  const { pathname, search } = useLocation()
  return <output data-testid="where">{pathname + search}</output>
}

function renderPage(path = '/review/src') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/review/:sourceId" element={<ReviewPage />} />
        <Route path="*" element={null} />
      </Routes>
      <Where />
    </MemoryRouter>,
  )
}

afterEach(() => vi.unstubAllGlobals())

test('shows each concept with its status, whether it is new, and a past deletion', async () => {
  stub(() => windowDoc())
  renderPage()
  const shame = await screen.findByRole('article', { name: 'shame' })
  expect(within(shame).getByText('Is this the same as “shame”, which is already in your atlas?')).toBeInTheDocument()
  expect(within(shame).getByRole('button', { name: 'Same as “shame”' })).toBeInTheDocument()
  expect(within(shame).getByTestId('status-line')).toHaveTextContent(HYPOTHESIS)
  expect(within(shame).getByRole('note')).toHaveTextContent(/You removed this on/)
  expect(within(shame).getByRole('button', { name: 'Make new rune of shame' })).toBeInTheDocument()
  expect(within(shame).queryByRole('button', { name: 'Edit shame' })).toBeNull()
  const dread = screen.getByRole('article', { name: 'dread' })
  expect(within(dread).getByText('New')).toBeInTheDocument()
  expect(within(dread).getByText(/it becomes a new rune/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Commit to the atlas' })).toBeDisabled()
})

test('rejecting a concept warns about its relationships, then sends the decision', async () => {
  const calls = stub(() => windowDoc())
  renderPage()
  const dread = await screen.findByRole('article', { name: 'dread' })
  fireEvent.click(within(dread).getByRole('button', { name: 'Reject dread' }))
  expect(within(dread).getByText(/This also rejects 1 connection/)).toBeInTheDocument()
  fireEvent.change(within(dread).getByRole('combobox'), { target: { value: 'over_reach' } })
  fireEvent.click(within(dread).getByRole('button', { name: 'Confirm rejecting dread' }))
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true))
  const put = calls.find((c) => c.method === 'PUT')
  if (!put) throw new Error('no PUT')
  expect(decodeURIComponent(put.url)).toContain('/review/items/node:dread')
  expect(await put.json()).toMatchObject({ verdict: 'rejected', reason: 'over_reach' })
})

test('a connection is said as a sentence, and what approving it does is said too', async () => {
  const end = (name: string, type: ReviewConcept['type']) => ({ key: null, node_id: name, type, name })
  const connection = { key: 'edge:1', context: null, valid_from: null, valid_to: null, attributes: {}, status: 'stated' as const, status_line: '', is_hypothesis: false, quotes: [], decision: null, note: null }
  stub(() =>
    windowDoc({
      relationships: [
        { ...connection, type: 'LED_TO', from_end: end('dread', 'feeling'), to_end: end('going quiet', 'behaviour') },
        { ...connection, key: 'edge:2', type: 'HOLDS', from_end: end('Me', 'person'), to_end: end('I am too much', 'belief') },
      ],
    }),
  )
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: /^Connections/ }))
  const card = await screen.findByRole('article', { name: '“dread” led to “going quiet”' })
  expect(within(card).getByText(/a line joins the two runes/)).toBeInTheDocument()
  expect(screen.getByRole('article', { name: 'You hold “I am too much”' })).toBeInTheDocument()
  expect(screen.queryByText('Relationship')).not.toBeInTheDocument()
})

const SAID = [{ statement_key: 'statement:s1', quote: 'An invented quote.', speaker_role: 'self' as const }]
const DREAD = { key: null, node_id: 'dread', type: 'feeling' as const, name: 'dread' }

function change(more: Partial<ReviewChange>): ReviewChange {
  return {
    key: 'change:mark|dread',
    action: 'mark',
    concept: DREAD,
    relationship: null,
    before: null,
    after: 'resolved',
    why: 'You said it is behind you.',
    quotes: SAID,
    decision: null, note: null,
    ...more,
  }
}

test('a suggested change says what a yes would do, and is approved on its own', async () => {
  const calls = stub(() => windowDoc({ changes: [change({})] }))
  renderPage()
  const card = await screen.findByRole('article', { name: 'Mark “dread” as resolved' })
  expect(within(card).getByText('nothing yet')).toBeInTheDocument()
  expect(within(card).getByText('Suggestion')).toBeInTheDocument()
  expect(within(card).getByText('An invented quote.')).toBeInTheDocument()
  // It is approved or rejected as it stands.
  expect(within(card).queryByRole('button', { name: /^Edit/ })).toBeNull()
  // The button for the rest does not speak for it.
  expect(screen.getByRole('button', { name: 'Approve all that is new' })).toBeInTheDocument()
  fireEvent.click(within(card).getByRole('button', { name: /^Approve/ }))
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true))
  expect(decodeURIComponent(calls.find((c) => c.method === 'PUT')?.url ?? '')).toContain('/items/change:mark|dread')
})

test('every kind of change reads as a sentence', () => {
  const relationship = { type: 'HOLDS' as const, from_name: 'Me', to_name: 'I am too much' }
  expect(
    [
      change({ action: 'rename', after: 'the old dread' }),
      change({ action: 'describe', after: 'x' }),
      change({ action: 'move', after: 'body_health' }),
      change({ action: 'retype', after: 'belief' }),
      change({ action: 'merge', after: 'fear' }),
      change({ action: 'delete', after: null }),
      change({ action: 'end', concept: null, relationship, after: '2026-03-09' }),
    ].map(sentence),
  ).toEqual([
    'Call “dread” “the old dread” instead',
    'Describe “dread” differently',
    'Move “dread” to Body & Health',
    'Change the type of “dread” to belief',
    'Fold “dread” into “fear”: they are one and the same',
    'Delete “dread”',
    'No longer so: You hold “I am too much”',
  ])
})

const said = (id: string, more = {}) => ({
  statement_key: `statement:${id}`,
  quote: `Invented words ${id}.`,
  speaker_role: 'self' as const,
  stance: 'supports' as const,
  basis: 'explicit' as const,
  left_out: false,
  ...more,
})
const REHEARSING = concept('rehearsing first', {
  type: 'behaviour',
  aliases: ['rewriting messages', 'practising'],
  quotes: [said('s1'), said('s2')],
  folded: [
    { key: 'behaviour|rewriting messages', type: 'behaviour', name: 'rewriting messages', statement_keys: ['statement:s1'], made_own: false },
    { key: 'belief|I must not slip', type: 'belief', name: 'I must not slip', statement_keys: ['statement:s2'], made_own: false },
  ],
})

test('a rune shows what else was said for it, and either can be taken out of it', async () => {
  let shown = REHEARSING
  const calls = stub(() => windowDoc({ concepts: [shown] }))
  renderPage()
  const card = await screen.findByRole('article', { name: 'rehearsing first' })
  expect(within(card).getByText('Also said as')).toBeInTheDocument()
  // Named once: as something folded in, and not again among its other names.
  expect(within(card).getByText('Also called practising')).toBeInTheDocument()
  expect(within(card).getByText(/· belief/)).toBeInTheDocument()

  shown = { ...REHEARSING, quotes: [said('s1', { left_out: true }), said('s2')], decision: { ...DECIDED, verdict: 'edited' } }
  fireEvent.click(within(card).getByRole('button', { name: 'Not this one: Invented words s1.' }))
  expect(await within(card).findByText('Not in this rune')).toBeInTheDocument()
  const puts = () => calls.filter((call) => call.method === 'PUT')
  expect(await puts()[0]?.json()).toMatchObject({ verdict: 'edited', edited: { left_out: ['s1'] } })

  // With those words out, taking the other out too would leave the rune nothing.
  expect(within(card).queryByRole('button', { name: 'Make its own rune: I must not slip' })).toBeNull()
  shown = REHEARSING
  fireEvent.click(within(card).getByRole('button', { name: 'Put back: Invented words s1.' }))
  await vi.waitFor(() => expect(within(card).queryByText('Not in this rune')).toBeNull())
  expect(await puts()[1]?.json()).toMatchObject({ edited: { left_out: [] } })

  shown = { ...REHEARSING, folded: REHEARSING.folded.map((f, i) => ({ ...f, made_own: i === 1 })) }
  fireEvent.click(within(card).getByRole('button', { name: 'Make its own rune: I must not slip' }))
  expect(await within(card).findByText('Its own rune')).toBeInTheDocument()
  expect(within(card).getByText('Goes to “I must not slip”')).toBeInTheDocument()
  expect(await puts()[2]?.json()).toMatchObject({ edited: { made_own: ['belief|I must not slip'] } })

  fireEvent.click(within(card).getByRole('button', { name: 'Put back: I must not slip' }))
  await vi.waitFor(() => expect(puts()).toHaveLength(4))
  expect(await puts()[3]?.json()).toMatchObject({ edited: { made_own: [] } })
})

test('an event read as a turning point asks, and the answer is the owner\'s', async () => {
  let shown = concept('Handing in the keys', { type: 'event', kind: 'life_event', attributes: { life_turned: 'suggested' } })
  const calls = stub(() => windowDoc({ concepts: [shown] }))
  renderPage()
  const card = await screen.findByRole('article', { name: 'Handing in the keys' })
  expect(within(card).getByText(/Event · life event/)).toBeInTheDocument()
  expect(within(card).getByText('This may have been a turning point for you. Was it one?')).toBeInTheDocument()
  shown = { ...shown, attributes: { ...shown.attributes, turning_point: 'turning_point' } }
  fireEvent.click(within(card).getByRole('button', { name: 'It was' }))
  expect(await within(card).findByText('You said this was a turning point.')).toBeInTheDocument()
  const put = calls.find((call) => call.method === 'PUT')
  expect(await put?.json()).toMatchObject({
    verdict: 'edited',
    edited: { attributes: { life_turned: 'suggested', turning_point: 'turning_point' } },
  })
})

test('the only words behind a rune cannot be taken out: it is rejected instead', async () => {
  // A rune that was only given a lasting name shows what it was read as, and stays whole.
  const renamed = concept('dread', {
    folded: [{ key: 'feeling|a bad feeling', type: 'feeling', name: 'a bad feeling', statement_keys: ['statement:s1'], made_own: false }],
  })
  stub(() => windowDoc({ concepts: [renamed] }))
  renderPage()
  const dread = await screen.findByRole('article', { name: 'dread' })
  expect(within(dread).queryByRole('button', { name: /^Not this one/ })).toBeNull()
  expect(within(dread).getByText('a bad feeling')).toBeInTheDocument()
  expect(within(dread).queryByRole('button', { name: /^Make its own rune/ })).toBeNull()
})

const SPOKEN: ReviewWindow['statements'][number] = {
  key: 'statement:s1',
  quote: 'Invented words.',
  speaker_role: 'self',
  text: 'They spoke.',
  kind: 'report',
  about_time_text: null,
  about_from: null,
  about_to: null,
  evidence_for: [],
  decision: null,
  note: null,
}
const LINE: ReviewWindow['relationships'][number] = {
  key: 'edge:LED_TO|dread|shame|',
  type: 'LED_TO',
  from_end: { key: 'node:dread', node_id: 'dread', type: 'feeling', name: 'dread' },
  to_end: { key: 'node:shame', node_id: 'shame', type: 'feeling', name: 'shame' },
  context: null,
  valid_from: null,
  valid_to: null,
  attributes: {},
  status: 'stated',
  status_line: 'Stated: you have said this yourself.',
  is_hypothesis: false,
  quotes: [],
  decision: null,
  note: null,
}

test('with the runes decided a review can be finished: what was said is optional, and connections left are named', async () => {
  const runes = [concept('dread', { decision: DECIDED }), concept('shame', { decision: DECIDED })]
  stub(() => windowDoc({ concepts: runes, relationships: [LINE], statements: [SPOKEN], total: 3, decided: 2, can_commit: true }))
  renderPage()
  // Opened at what is left to decide, and never at the list of everything said.
  expect(await screen.findByRole('heading', { name: /^Connections/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Commit to the atlas' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Approve all remaining' })).toBeEnabled()
  expect(screen.getByText('1 connection is not decided. If you commit now, it is added as proposed.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^Everything that was said\s*optional/ }))
  expect(screen.getByRole('article', { name: 'Said: They spoke.' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Approve these/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'On to connections' })).toBeInTheDocument()
})

test('two decisions made quickly are sent one after the other, and the later answer is the one shown', async () => {
  const approved = (name: string) => concept(name, { decision: { ...DECIDED } })
  // What the server holds after each decision, in the order it takes them.
  const afterDread = windowDoc({ concepts: [approved('dread'), concept('shame')], decided: 1 })
  const afterBoth = windowDoc({ concepts: [approved('dread'), approved('shame')], decided: 2, can_commit: true })
  const puts: string[] = []
  let answerFirst: (() => void) | undefined
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const reply = (doc: ReviewWindow) =>
        new Response(JSON.stringify(doc), { status: 200, headers: { 'content-type': 'application/json' } })
      if (request.method !== 'PUT') return reply(windowDoc({ concepts: [concept('dread'), concept('shame')] }))
      puts.push(decodeURIComponent(request.url))
      if (puts.length > 1) return reply(afterBoth)
      // The first decision is slow to be answered.
      await new Promise<void>((resolve) => (answerFirst = resolve))
      return reply(afterDread)
    }),
  )
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: 'Approve dread' }))
  fireEvent.click(screen.getByRole('button', { name: 'Approve shame' }))
  await vi.waitFor(() => expect(answerFirst).toBeDefined())
  // The second waits its turn: sent now, its answer could come back first and be overwritten.
  expect(puts).toHaveLength(1)
  answerFirst?.()
  await vi.waitFor(() => expect(puts).toHaveLength(2))
  expect(puts[1]).toContain('/review/items/node:shame')
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Commit to the atlas' })).toBeEnabled())
})

test('commit is enabled once every item is decided', async () => {
  stub(() =>
    windowDoc({ decided: 2, can_commit: true, concepts: windowDoc().concepts.map((c) => ({ ...c, decision: { verdict: 'approved', reason: null, edited: null, as_new: false, carried: false, decided_at: '2026-12-05T10:00:00Z' } })) }),
  )
  renderPage()
  expect(await screen.findByRole('button', { name: 'Commit to the atlas' })).toBeEnabled()
  expect(screen.getAllByTestId('verdict')[0]).toHaveTextContent('Approved')
})

test('a source nothing was found in says so, and one press puts it away', async () => {
  const calls = stub(() => windowDoc({ concepts: [], total: 0, decided: 0, can_commit: true }))
  renderPage()
  expect(await screen.findByText(/Nothing was found in this/)).toBeInTheDocument()
  expect(screen.queryByText(/of 0 decided/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Commit to the atlas' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Put it away' }))
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.endsWith('/review/commit'))).toBe(true))
})

test('the quality page shows counts by item, type, source and week, and no names', async () => {
  const counts = { approved: 8, edited: 1, rejected: 1, changed_after: 0, deleted_after: 1, restored_after: 0 }
  stub(() => ({
    total: counts,
    by_item_kind: [{ key: 'node', ...counts }],
    by_concept_type: [{ key: 'feeling', ...counts }],
    by_change: [{ key: 'mark', ...counts }],
    outcomes: [{ source_id: 'src', found: 10, joined: 6, new: 3, rejected: 1 }],
    by_source: [
      { source_id: 'src', title: 'Invented journal', kind: 'journal', occurred_at: '2026-01-05T09:00:00Z', ...counts },
    ],
    by_week: [{ week_of: '2026-11-30', ...counts }],
    by_reason: [{ reason: 'over_reach', count: 1 }],
  }))
  render(
    <MemoryRouter>
      <QualityPage />
    </MemoryRouter>,
  )
  const byType = await screen.findByRole('table', { name: 'By concept type' })
  expect(screen.getByRole('table', { name: /Suggested changes/ })).toHaveTextContent('Mark where it stands')
  const feeling = within(byType).getByRole('row', { name: /Feeling/ })
  expect(within(feeling).getAllByRole('cell').map((c) => c.textContent)).toEqual(['8', '1', '1', '0', '1', '20%'])
  expect(screen.getByRole('table', { name: 'Reasons given' })).toHaveTextContent('Reads too much into it1')
  expect(screen.getByRole('table', { name: 'By source' })).toHaveTextContent(/Invented journal · Journal entry/)
  const became = within(screen.getByRole('table', { name: /What became of the runes/ })).getByRole('row', { name: /Invented/ })
  expect(within(became).getAllByRole('cell').map((c) => c.textContent)).toEqual(['10', '6', '3', '1'])
})

test('a new person asks who they are, and the answer is saved as an edit', async () => {
  const father = concept('my dad', {
    type: 'person',
    life_area: 'family',
    attributes: { relationship_to_owner: 'father' },
    aliases: ['my father', 'Pabbi'],
  })
  const calls = stub(() => windowDoc({ concepts: [father, concept('dread')] }))
  renderPage()
  const card = await screen.findByRole('article', { name: 'my dad' })
  // Who he is sits beside the type, and a name that only restates it is left out.
  expect(within(card).getByText(/Person\s+· father · Family/)).toBeInTheDocument()
  expect(within(card).getByText('Also called Pabbi')).toBeInTheDocument()
  expect(within(card).getByRole('form', { name: 'Who is my dad?' })).toBeInTheDocument()

  const form = within(card).getByRole('form', { name: 'Who is my dad?' })
  fireEvent.change(within(form).getByLabelText('The name you use'), { target: { value: 'Jón' } })
  fireEvent.change(within(form).getByLabelText('Living or deceased'), { target: { value: 'living' } })
  fireEvent.change(within(form).getByLabelText('In your life'), { target: { value: 'current' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save who this is' }))
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true))
  const put = calls.find((c) => c.method === 'PUT')
  if (!put) throw new Error('no PUT')
  expect(await put.json()).toMatchObject({
    verdict: 'edited',
    edited: {
      name: 'Jón',
      aliases: ['my father', 'Pabbi', 'my dad'],
      attributes: { relationship_to_owner: 'father', vital_status: 'living', time_status: 'current' },
    },
  })
})


function decidedDoc() {
  return windowDoc({ decided: 2, can_commit: true, concepts: windowDoc().concepts.map((c) => ({ ...c, decision: DECIDED })) })
}

test('after a commit the review leads to the source, or on to the map from the first meeting', async () => {
  stub(decidedDoc)
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: 'Commit to the atlas' }))
  expect(await screen.findByText('/sources/src')).toBeInTheDocument()
})

test('from the first meeting a commit leads on to the map, which waits for it', async () => {
  stub(decidedDoc)
  renderPage('/review/src?then=atlas')
  fireEvent.click(await screen.findByRole('button', { name: 'Commit to the atlas' }))
  expect(await screen.findByText('/atlas?arriving=src')).toBeInTheDocument()
})

/** What the server would answer: it keeps what is approved. */
function keeping(names: string[]) {
  const taken = new Set<string>()
  const doc = () => {
    const concepts = [
      ...names.map((name) => concept(name)),
      concept('Ana', { type: 'person', needed_by: [] }),
    ].map((c) => (taken.has(c.key) ? { ...c, decision: DECIDED } : c))
    return windowDoc({ concepts, total: concepts.length, decided: taken.size, can_commit: taken.size === concepts.length })
  }
  const asked: { group: string; node_type: string | null; keys: string[] | null }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'POST') {
        const body = (await request.json()) as (typeof asked)[number]
        asked.push(body)
        for (const key of body.keys ?? []) taken.add(key)
      }
      return Response.json(doc())
    }),
  )
  return asked
}

test('a review goes one kind at a time, ten to a page, and approving a page leads on', async () => {
  const asked = keeping(Array.from({ length: 13 }, (_, index) => `invented ${index}`))
  renderPage()
  // People come first: who is who is needed for the rest.
  expect(await screen.findByRole('article', { name: 'Ana' })).toBeInTheDocument()
  expect(screen.getAllByRole('article')).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Approve these 1 and go on' }))
  await screen.findByRole('article', { name: 'invented 0' })
  expect(asked[0]).toEqual({ group: 'concepts', node_type: 'person', keys: ['node:Ana'] })
  expect(screen.getAllByRole('article')).toHaveLength(10)
  expect(screen.getByTestId('where')).toHaveTextContent('/review/src?step=feeling&page=1')
  fireEvent.click(screen.getByRole('button', { name: 'Approve these 10 and go on' }))
  await screen.findByRole('article', { name: 'invented 12' })
  expect(asked[1]?.keys).toHaveLength(10)
  expect(screen.getAllByRole('article')).toHaveLength(3)
  fireEvent.click(await screen.findByRole('button', { name: 'Approve these 3' }))
  expect(await screen.findByText(/Everything is decided/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Commit to the atlas' })).toBeEnabled()
})

test('the address says where in the review the owner is, and any kind can be gone to', async () => {
  keeping(Array.from({ length: 13 }, (_, index) => `invented ${index}`))
  renderPage('/review/src?step=feeling&page=2')
  expect(await screen.findByRole('article', { name: 'invented 10' })).toBeInTheDocument()
  expect(screen.getAllByRole('article')).toHaveLength(3)
  fireEvent.click(screen.getByRole('button', { name: /^People/ }))
  expect(screen.getByRole('article', { name: 'Ana' })).toBeInTheDocument()
})

test('a note is written on a finding, and shown there', async () => {
  let note: string | null = null
  const calls = stub(() => windowDoc({ concepts: [concept('dread', { note })] }))
  renderPage()
  const dread = await screen.findByRole('article', { name: 'dread' })
  fireEvent.click(within(dread).getByRole('button', { name: 'Add a note on dread' }))
  fireEvent.change(within(dread).getByRole('textbox'), { target: { value: 'Too strong.' } })
  note = 'Too strong.'
  fireEvent.click(within(dread).getByRole('button', { name: 'Save note' }))
  expect(await within(dread).findByText('Your note')).toBeInTheDocument()
  expect(within(dread).getByRole('button', { name: 'Change the note on dread' })).toBeInTheDocument()
  // It decides nothing.
  expect(within(dread).getByText('Not decided')).toBeInTheDocument()
  const sent = calls.find((call) => call.method === 'PUT')
  expect(sent?.url).toMatch(/review\/notes$/)
  expect(await sent?.json()).toEqual({ key: 'node:dread', text: 'Too strong.' })
})

test('something missed is kept with its kind, and can be removed', async () => {
  const kept = { id: 'm1', about: 'need', text: 'Rest.' }
  const calls = stub((request) =>
    request.method === 'POST' ? [kept] : request.url.includes('/missed') ? [] : windowDoc(),
  )
  renderPage()
  const form = await screen.findByRole('form', { name: 'Something was missed', hidden: true })
  const keep = within(form).getByRole('button', { name: 'Keep this', hidden: true })
  expect(keep).toBeDisabled()
  fireEvent.change(within(form).getByLabelText('What kind of thing'), { target: { value: 'need' } })
  fireEvent.change(within(form).getByLabelText('What was missed'), { target: { value: 'Rest.' } })
  fireEvent.click(keep)
  fireEvent.click(await screen.findByRole('button', { name: 'Remove “Rest.”', hidden: true }))
  await vi.waitFor(() => expect(screen.queryByText('Rest.')).not.toBeInTheDocument())
  expect(calls.some((call) => call.method === 'DELETE' && call.url.endsWith('/review/missed/m1'))).toBe(true)
})

test('the report is read before it can be downloaded', async () => {
  stub(() => ({ markdown: '# An invented report' }))
  render(<FeedbackReport />)
  expect(screen.queryByRole('button', { name: 'Download' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Read the report' }))
  expect(await screen.findByRole('region', { name: 'The report' })).toHaveTextContent('# An invented report')
  expect(screen.getByRole('button', { name: 'Download' })).toBeInTheDocument()
})
