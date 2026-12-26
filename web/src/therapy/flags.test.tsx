import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import BringToTherapy from './BringToTherapy'
import FlagList from './FlagList'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

// Invented words only.
function flag(id: string, more: object = {}) {
  return {
    id,
    target_kind: 'node',
    target_id: 'n1',
    part: null,
    note: '',
    created_at: '2027-02-01T10:00:00Z',
    text: 'dread',
    status_line: null,
    is_hypothesis: false,
    speaker_role: null,
    source_id: null,
    segment_id: null,
    node_id: 'n1',
    edge_id: null,
    ...more,
  }
}

interface Sent {
  method: string
  path: string
  body: unknown
}

/** Keep a list of flags as the server would, and every request that changes it. */
function stub(start: object[] = []) {
  let flags = [...start] as { id: string }[]
  const sent: Sent[] = []
  const json = { 'content-type': 'application/json' }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      if (request.method === 'GET') return new Response(JSON.stringify({ flags }), { status: 200, headers: json })
      const body = request.method === 'DELETE' ? null : await request.json()
      sent.push({ method: request.method, path, body })
      if (request.method === 'PUT') {
        const made = flag('f-new', { target_kind: body.target_kind, target_id: body.target_id, part: body.part })
        flags = [...flags, made]
        return new Response(JSON.stringify(made), { status: 200, headers: json })
      }
      if (request.method === 'DELETE') {
        flags = flags.filter((row) => `/therapy/flags/${row.id}` !== path)
        return new Response(null, { status: 204 })
      }
      if ((body as { resolved?: boolean }).resolved) flags = flags.filter((row) => `/therapy/flags/${row.id}` !== path)
      else flags = flags.map((row) => (`/therapy/flags/${row.id}` === path ? { ...row, ...(body as object) } : row))
      return new Response(JSON.stringify({}), { status: 200, headers: json })
    }),
  )
  return sent
}

test('one press flags a thing and a second takes the flag off', async () => {
  const sent = stub()
  render(<BringToTherapy kind="node" id="n1" name="dread" />)

  const button = await screen.findByRole('button', { name: 'Bring to therapy: dread' })
  await waitFor(() => expect(button).toBeEnabled())
  expect(button).toHaveAttribute('aria-pressed', 'false')
  fireEvent.click(button)

  const flagged = await screen.findByRole('button', { name: 'Flagged for therapy: dread' })
  expect(flagged).toHaveAttribute('aria-pressed', 'true')
  expect(sent).toEqual([{ method: 'PUT', path: '/therapy/flags', body: { target_kind: 'node', target_id: 'n1', part: null } }])
  await waitFor(() => expect(flagged).toBeEnabled())
  fireEvent.click(flagged)

  expect(await screen.findByRole('button', { name: 'Bring to therapy: dread' })).toBeInTheDocument()
  expect(sent[1]).toEqual({ method: 'DELETE', path: '/therapy/flags/f-new', body: null })
})

test('every control for the same thing shows the same state, and a line of a summary names its place', async () => {
  const sent = stub([flag('f1', { target_kind: 'insight', target_id: 'i1', part: 2 })])
  render(
    <>
      <BringToTherapy kind="insight" id="i1" part={2} name="this paragraph" />
      <BringToTherapy kind="insight" id="i1" part={2} name="this paragraph" />
      <BringToTherapy kind="insight" id="i1" part={0} name="another paragraph" />
    </>,
  )

  expect(await screen.findAllByRole('button', { name: 'Flagged for therapy: this paragraph' })).toHaveLength(2)
  const other = screen.getByRole('button', { name: 'Bring to therapy: another paragraph' })
  fireEvent.click(other)
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]?.body).toEqual({ target_kind: 'insight', target_id: 'i1', part: 0 })
})

test('the list shows what is flagged, with its label, its place and the owner’s note', async () => {
  const sent = stub([
    flag('f1', { note: 'Why does this keep coming back' }),
    flag('f2', {
      target_kind: 'statement',
      target_id: 't1',
      text: 'Dread again on Sunday night.',
      speaker_role: 'self',
      source_id: 's1',
      segment_id: 'g1',
      node_id: null,
    }),
    flag('f3', { target_kind: 'derived', target_id: 'd1', text: 'wanting rest and fearing it', is_hypothesis: true, node_id: null }),
  ])
  render(
    <MemoryRouter>
      <FlagList />
    </MemoryRouter>,
  )

  const rows = within(await screen.findByRole('list', { name: 'Flagged to bring up' })).findAllByRole('listitem')
  const [concept, said, guess] = await rows
  if (!concept || !said || !guess) throw new Error('three rows expected')
  expect(within(concept).getByText('Why does this keep coming back')).toBeInTheDocument()
  expect(within(concept).getByRole('link', { name: 'Open' })).toHaveAttribute('href', '/atlas?node=n1')
  expect(within(said).getByText('“Dread again on Sunday night.”')).toBeInTheDocument()
  expect(within(said).getByRole('link', { name: 'Open' })).toHaveAttribute('href', '/sources/s1?quote=t1#segment-g1')
  // A guess keeps its label here too.
  expect(within(guess).getByText('Hypothesis')).toBeInTheDocument()

  fireEvent.click(within(concept).getByRole('button', { name: 'Brought up' }))
  await waitFor(() => expect(sent).toEqual([{ method: 'PATCH', path: '/therapy/flags/f1', body: { resolved: true } }]))
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2))
})

test('a note is written on a flag', async () => {
  const sent = stub([flag('f1')])
  render(
    <MemoryRouter>
      <FlagList />
    </MemoryRouter>,
  )

  fireEvent.click(await screen.findByRole('button', { name: 'Add a note' }))
  fireEvent.change(screen.getByLabelText('Why you want to bring it up'), { target: { value: 'It was there all week' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => expect(sent).toEqual([{ method: 'PATCH', path: '/therapy/flags/f1', body: { note: 'It was there all week' } }]))
  expect(await screen.findByText('It was there all week')).toBeInTheDocument()
})

test('with nothing flagged the list says where the control is', async () => {
  stub()
  render(
    <MemoryRouter>
      <FlagList />
    </MemoryRouter>,
  )

  expect(await screen.findByText(/Nothing is flagged/)).toBeInTheDocument()
})
