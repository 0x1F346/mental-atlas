import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { MusicButton, MusicProvider } from '../sound/Music'
import MapPage from './MapPage'
import { link, mapOf, mark } from './testMap'
import type { Chapter, Landmark, MapDocument, NodeDetail, Relationship } from './types'

const said = (id: string, chapters: Chapter[], more = {}) => mark(id, { chapters, placed_by: 'said', ...more })

const mum = said('Mum', ['childhood', 'adolescence', 'adulthood'], { type: 'person', life_area: 'family' })
const swing = said('the swing', ['childhood'], { type: 'event', life_area: 'family' })
const job = said('the job', ['adulthood'], { type: 'situation' })
const worry = mark('worry', { is_hypothesis: true, status: 'hypothesis' })

const LINKS = [
  link('Mum', 'the swing', { chapters: ['childhood'] }),
  link('the job', 'Mum', { chapters: ['adulthood'] }),
  link('the swing', 'the job', { crosses: true, is_hypothesis: true }),
]

let map: MapDocument
let sent: { method: string; path: string; body: unknown }[]

function detail(node: Landmark): NodeDetail {
  const relationships = LINKS.filter((one) => one.from_id === node.id || one.to_id === node.id).map((one): Relationship => {
    const out = one.from_id === node.id
    const other = map.landmarks.find((item) => item.id === (out ? one.to_id : one.from_id)) as Landmark
    return {
      edge_id: one.id,
      type: one.type,
      direction: out ? 'out' : 'in',
      status: one.is_hypothesis ? 'hypothesis' : 'stated',
      status_line: 's',
      is_hypothesis: one.is_hypothesis,
      evidence_count: 1,
      valid_from: null,
      valid_to: null,
      chapters: one.chapters,
      crosses: one.crosses,
      other_chapters: other.chapters,
      other: { id: other.id, type: other.type, kind: null, name: other.name, status: 'stated', status_line: 's', is_hypothesis: false, labels: {} },
    }
  })
  return { ...node, description: null, attributes: {}, aliases: [], also_in: [], relationships } as unknown as NodeDetail
}

const quote = (id: string, words: string, chapters: Chapter[]) => ({
  id,
  stance: 'supports',
  basis: 'explicit',
  statement_id: `st-${id}`,
  quote: words,
  text: words,
  kind: 'event',
  speaker_role: 'self',
  said_at: '2026-01-12T10:00:30Z',
  start_ms: null,
  end_ms: null,
  segment_id: 'seg',
  source_id: 'src',
  source_title: 'Invented session',
  source_occurred_at: '2026-01-12T10:00:00Z',
  audio_media_id: null,
  chapters,
})

beforeEach(() => {
  map = mapOf([mum, swing, job, worry], LINKS)
  sent = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      const answer = (body: unknown, status = 200) =>
        new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
      if (request.method !== 'GET') {
        const body: unknown = await request.json()
        sent.push({ method: request.method, path: pathname, body })
        if (pathname === '/api/v1/chapters') return answer(body)
        const id = decodeURIComponent(pathname.split('/').at(-1) ?? '')
        const { chapters } = (body as { changes: { chapters: Chapter[] } }).changes
        map = {
          ...map,
          landmarks: map.landmarks.map((one) => (one.id === id ? { ...one, chapters, placed_by: 'owner' } : one)),
        }
        return answer({ id: 'j1', status: 'succeeded', error: null })
      }
      if (pathname === '/api/v1/map') return answer(map)
      if (pathname === '/api/v1/sources') return answer([])
      if (pathname === '/api/v1/overlays') return answer({ frameworks: [] })
      const [, id = '', evidence] = /nodes\/([^/]+)(\/evidence)?/.exec(decodeURIComponent(pathname)) ?? []
      const node = map.landmarks.find((one) => one.id === id)
      if (!node) return answer({ error: { code: 'not_found', message: '' } }, 404)
      if (!evidence) return answer(detail(node))
      return answer({
        target_kind: 'node',
        target_id: id,
        title: id,
        status: 'stated',
        status_line: 'Stated: you have said this yourself.',
        is_hypothesis: false,
        items: [quote('q1', 'She pushed the swing', ['childhood']), quote('q2', 'She rang about the job', ['adulthood'])],
      })
    }),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function Address() {
  return <output data-testid="address">{useLocation().search}</output>
}

async function open(at = '/atlas') {
  render(
    <MemoryRouter initialEntries={[at]}>
      <MapPage />
      <Address />
    </MemoryRouter>,
  )
  return screen.findByRole('group', { name: 'Your universe' })
}

const names = (sky: HTMLElement) =>
  within(sky)
    .getAllByRole('button')
    .filter((one) => one.classList.contains('lm'))
    .map((one) => one.getAttribute('aria-label'))
const slider = () => screen.getByRole('slider', { name: 'Chapter' })
const slideTo = (name: string) => fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${name}, `) }))

test('the whole life is what the atlas opens on, with everything in it', async () => {
  const sky = await open()
  expect(names(sky)).toHaveLength(4)
  expect(slider()).toHaveAttribute('aria-valuetext', 'Whole life')
  expect(screen.getByRole('button', { name: 'Whole life' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Childhood, 2 runes' })).toHaveAttribute('aria-pressed', 'false')
})

test('sliding shows one chapter, says so, and is kept in the address', async () => {
  const sky = await open()
  fireEvent.change(slider(), { target: { value: '0' } })
  expect(names(sky)).toEqual(['Person: Mum (stated)', 'Event: the swing (stated)'])
  expect(slider()).toHaveAttribute('aria-valuetext', 'Childhood')
  expect(screen.getByRole('heading', { name: 'Childhood' })).toBeInTheDocument()
  expect(screen.getByTestId('address')).toHaveTextContent('?chapter=childhood')
  // A part of life with nothing in this chapter goes dark, and keeps its name.
  expect(within(sky).getByRole('button', { name: 'Work & Interests, nothing from this time yet' })).toHaveAttribute('data-light', 'dark')

  fireEvent.click(screen.getByRole('button', { name: 'Whole life' }))
  expect(names(sky)).toHaveLength(4)
  expect(screen.getByTestId('address')).toHaveTextContent('')
})

test('pressing the middle of the slider from the whole life opens the middle chapter', async () => {
  await open()
  fireEvent.click(slider())
  expect(slider()).toHaveAttribute('aria-valuetext', 'Adolescence')
})

test('an address with a chapter opens on it', async () => {
  const sky = await open('/atlas?chapter=adulthood')
  // What has no time yet is here for now, and says so.
  expect(names(sky)).toEqual([
    'Person: Mum (stated)',
    'Situation: the job (stated)',
    'Feeling: worry (hypothesis), no time given',
  ])
})

test('someone in several chapters stays open while their connections change with the slider', async () => {
  const sky = await open('/atlas?chapter=childhood')
  fireEvent.click(within(sky).getByRole('button', { name: 'Person: Mum (stated)' }))
  expect(await within(sky).findByRole('button', { name: 'Relationship: Mum led to the swing' })).toBeInTheDocument()
  expect(within(sky).queryByRole('button', { name: /^Relationship: the job/ })).toBeNull()
  const panel = screen.getByRole('complementary', { name: 'Evidence' })
  // The other chapter is one press away, with what it holds.
  expect(within(panel).getByText('the job')).toBeInTheDocument()

  fireEvent.click(within(panel).getByRole('button', { name: 'In adulthood' }))
  expect(await within(sky).findByRole('button', { name: 'Relationship: the job led to Mum' })).toBeInTheDocument()
  expect(within(sky).queryByRole('button', { name: /the swing/ })).toBeNull()
  expect(screen.getByRole('complementary', { name: 'Evidence' })).toBeInTheDocument()
  expect(slider()).toHaveAttribute('aria-valuetext', 'Adulthood')
})

test('what was said about the open chapter is read first', async () => {
  const sky = await open('/atlas?chapter=childhood')
  fireEvent.click(within(sky).getByRole('button', { name: 'Person: Mum (stated)' }))
  const quotes = await screen.findByRole('region', { name: 'Quotes' })
  expect(within(quotes).getByRole('heading', { name: 'About childhood' })).toBeInTheDocument()
  expect(within(quotes).getAllByText(/^“/).map((one) => one.textContent)).toEqual([
    '“She pushed the swing”',
    '“She rang about the job”',
  ])
})

test('a connection that crosses into another chapter is a sign that leads there', async () => {
  const sky = await open('/atlas?chapter=childhood')
  fireEvent.click(within(sky).getByRole('button', { name: 'Event: the swing (stated)' }))
  const sign = await within(sky).findByRole('button', { name: 'Go to the job, in Adulthood' })
  // Nobody has said the two are connected, and the sign does not leave that out.
  expect(sign).toHaveTextContent('Hypothesis')
  fireEvent.click(sign)
  expect(slider()).toHaveAttribute('aria-valuetext', 'Adulthood')
  expect(await screen.findByRole('heading', { name: 'the job', level: 2 })).toBeInTheDocument()
  expect(within(sky).getByRole('button', { name: 'Situation: the job (stated)' })).toHaveAttribute('aria-pressed', 'true')
})

test('what is open closes when the slider leaves its chapter', async () => {
  const sky = await open('/atlas?chapter=childhood')
  fireEvent.click(within(sky).getByRole('button', { name: 'Event: the swing (stated)' }))
  await screen.findByRole('complementary', { name: 'Evidence' })
  slideTo('Adulthood')
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Evidence' })).toBeNull())
})

test('the owner says when a thing was, and it is followed to where they put it', async () => {
  const sky = await open('/atlas?chapter=adulthood')
  fireEvent.click(within(sky).getByRole('button', { name: /^Feeling: worry/ }))
  const when = await screen.findByRole('region', { name: 'When this was' })
  expect(when).toHaveTextContent('Nothing says when this was')
  fireEvent.click(within(when).getByRole('button', { name: 'Childhood' }))
  fireEvent.click(within(when).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuetext', 'Childhood'))
  expect(sent).toEqual([
    { method: 'PATCH', path: '/api/v1/nodes/worry', body: { changes: { chapters: ['childhood'] }, confirm: false, reason: null } },
  ])
  await waitFor(() => expect(within(sky).getByRole('button', { name: 'Feeling: worry (hypothesis)' })).toBeInTheDocument())
  expect(await screen.findByText('You said so.')).toBeInTheDocument()
  // It can be given back to what was said.
  fireEvent.click(screen.getByRole('button', { name: 'Go by what was said instead' }))
  await waitFor(() => expect(sent.at(-1)?.body).toEqual({ changes: { chapters: [] }, confirm: false, reason: null }))
})

test('everything without a time can be placed from one list', async () => {
  await open('/atlas?chapter=childhood')
  expect(screen.getByText(/1 rune has no time yet and may belong here/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'When things were: 1 without a time' }))
  const card = screen.getByRole('complementary', { name: 'When things were' })
  expect(within(card).getByText('Hypothesis')).toBeInTheDocument()
  const row = within(card).getByRole('group', { name: 'When was worry?' })
  fireEvent.click(within(row).getByRole('button', { name: 'Childhood' }))
  fireEvent.click(within(row).getByRole('button', { name: 'Adolescence' }))
  fireEvent.click(within(card).getByRole('button', { name: 'Save 1' }))
  expect(await within(card).findByText('Everything in your atlas has its time.')).toBeInTheDocument()
  expect(sent[0]?.body).toMatchObject({ changes: { chapters: ['childhood', 'adolescence'] } })
})

test('what was ticked is still ticked after looking at something else', async () => {
  const sky = await open('/atlas?chapter=childhood')
  const arrange = () => fireEvent.click(screen.getByRole('button', { name: 'When things were: 1 without a time' }))
  const childhood = () =>
    within(screen.getByRole('group', { name: 'When was worry?' })).getByRole('button', { name: 'Childhood' })
  arrange()
  fireEvent.click(childhood())
  fireEvent.click(within(sky).getByRole('button', { name: 'Event: the swing (stated)' }))
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'When things were' })).toBeNull())
  arrange()
  expect(childhood()).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Save 1' }))
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ changes: { chapters: ['childhood'] } }))
})

test('music can be turned off when the map does not load', async () => {
  const param = () => new Proxy({}, { get: (_target, key) => (key === 'value' ? 1 : () => param()) })
  const node = (): unknown =>
    new Proxy({}, { get: (_target, key) => (key === 'connect' ? (to: unknown) => to : key === 'gain' || key === 'frequency' ? param() : () => param()), set: () => true })
  vi.stubGlobal(
    'AudioContext',
    class {
      currentTime = 0
      sampleRate = 100
      destination = {}
      constructor() {
        return new Proxy(this, {
          get: (own, key) =>
            key in own
              ? own[key as keyof typeof own]
              : key === 'createBuffer'
                ? (_channels: number, length: number) => ({ getChannelData: () => new Float32Array(length) })
                : key === 'resume' || key === 'close'
                  ? async () => undefined
                  : () => node(),
        })
      }
    },
  )
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 500 })))
  const page = (failing: boolean) => (
    <MemoryRouter>
      <MusicProvider>{failing ? <MapPage /> : <MusicButton />}</MusicProvider>
    </MemoryRouter>
  )
  const { rerender } = render(page(false))
  fireEvent.click(screen.getByRole('button', { name: 'Quiet music' }))
  rerender(page(true))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your atlas.')
  fireEvent.click(screen.getByRole('button', { name: 'Quiet music' }))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Quiet music' })).toBeNull())
})

test('the year of birth and the ages are saved from the same place', async () => {
  await open()
  fireEvent.click(screen.getByRole('button', { name: /^When things were/ }))
  fireEvent.change(screen.getByLabelText('The year you were born'), { target: { value: '1990' } })
  fireEvent.change(screen.getByLabelText('Adulthood from age'), { target: { value: '21' } })
  fireEvent.submit(screen.getByRole('form', { name: 'When your chapters were' }))
  await waitFor(() =>
    expect(sent).toEqual([
      { method: 'PUT', path: '/api/v1/chapters', body: { birth_year: 1990, adolescence_from: 13, adulthood_from: 21 } },
    ]),
  )
})
