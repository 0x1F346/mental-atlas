import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, useNavigate } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import { NODE_TYPES } from '../api/generated/vocabulary'
import { GLYPHS } from '../cosmos/glyphs'
import { AskContext } from '../ljos/ask'
import { fadeOf, typeColour } from './appearance'
import CosmosMapRenderer from './CosmosMapRenderer'
import EvidencePanel from './EvidencePanel'
import { hiddenLandmarks } from './filters'
import MapPage from './MapPage'
import { glyphRadius } from './scene'
import { withConstellations } from './testMap'
import type { Evidence, EvidenceItem, Landmark, MapDocument, NodeDetail } from './types'

function landmark(id: string, more: Partial<Landmark> = {}): Landmark {
  return {
    id,
    type: 'feeling',
    kind: null,
    name: id,
    x: 300,
    y: 300,
    life_area: 'work',
    status: 'stated',
    status_line: 'Stated: you have said this yourself.',
    is_hypothesis: false,
    noticed_by: ['self'],
    evidence_count: 1,
    first_seen_at: '2026-01-12T10:00:00Z',
    last_seen_at: '2026-01-12T10:00:00Z',
    is_self: false,
    source_ids: ['s1'],
    labels: {},
    echoes: [],
    chapters: [],
    placed_by: 'none',
    ...more,
  }
}

const HYPOTHESIS: Pick<Landmark, 'status' | 'status_line' | 'is_hypothesis' | 'noticed_by'> = {
  status: 'hypothesis',
  status_line: 'Hypothesis: nobody has said this directly.',
  is_hypothesis: true,
  noticed_by: ['ai'],
}

const MAP: MapDocument = withConstellations({
  chapters: { birth_year: null, adolescence_from: 13, adulthood_from: 18 },
  links: [],
  layout_version: 1,
  unsorted_count: 0,
  territories: [],
  routes: [],
  markers: [],
  size: 1000,
  regions: [
    { key: 'work', name: 'Work', anchor: [300, 700], polygon: [[200, 600], [400, 600], [400, 800], [200, 800]], light: 0.5 },
    { key: 'self', name: 'Self', anchor: [500, 500], polygon: [[450, 450], [550, 450], [550, 550], [450, 550]], light: 0 },
  ],
  landmarks: [
    landmark('dread', { evidence_count: 4 }),
    landmark('shame', { ...HYPOTHESIS, x: 340, y: 380 }),
    landmark('found out', { type: 'belief', status: 'observed', noticed_by: ['therapist'], x: 380, y: 300 }),
  ],
})

function renderMap(props: Partial<Parameters<typeof CosmosMapRenderer>[0]> = {}) {
  const onSelectNode = vi.fn()
  const onSelectEdge = vi.fn()
  render(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set()}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={onSelectNode}
      onSelectEdge={onSelectEdge}
      {...props}
    />,
  )
  return { onSelectNode, onSelectEdge }
}

function mapGroup() {
  return screen.getByRole('group', { name: 'Your universe' })
}

test('every landmark is a button at its saved position, outlined by its status', () => {
  renderMap()
  const map = mapGroup()
  const dread = within(map).getByRole('button', { name: 'Feeling: dread (stated)' })
  const shame = within(map).getByRole('button', { name: 'Feeling: shame (hypothesis)' })
  const belief = within(map).getByRole('button', { name: 'Belief: found out (observed)' })
  expect([dread.dataset.x, dread.dataset.y]).toEqual(['300', '300'])
  expect([shame.dataset.x, shame.dataset.y]).toEqual(['340', '380'])
  expect(dread).toHaveClass('status-stated')
  expect(shame).toHaveClass('status-hypothesis')
  expect(belief).toHaveClass('status-observed')
  // The browser's own tooltip would come on top of the sky's box of words.
  expect(map.querySelector('[data-at][title]')).toBeNull()
})

/** jsdom has no pointer events of its own, so this is a mouse event that says it is one. */
const pointAt = (element: Element) =>
  fireEvent(element, Object.assign(new MouseEvent('pointermove', { bubbles: true }), { pointerId: 1, pointerType: 'mouse' }))

test('what is pointed at is named with its kind and a line about it, in one box', () => {
  const about = 'Comes when a mistake is seen by others.'
  const links: MapDocument['links'] = [
    { id: 'l1', type: 'LED_TO', from_id: 'dread', to_id: 'found out', is_hypothesis: false, evidence_count: 1, chapters: [], crosses: false },
    { id: 'l2', type: 'LED_TO', from_id: 'shame', to_id: 'dread', is_hypothesis: false, evidence_count: 3, chapters: [], crosses: false },
  ]
  const landmarks = MAP.landmarks.map((one) => (one.id === 'shame' ? { ...one, about } : one))
  renderMap({ document: { ...MAP, landmarks, links }, selectedNodeId: 'found out' })
  const map = mapGroup()
  const box = map.querySelector('.sky-words')
  expect(box).not.toHaveClass('shown')

  pointAt(screen.getByRole('button', { name: /^Feeling: shame/ }))
  expect(box).toHaveClass('shown')
  // A hypothesis says so here too.
  expect(box).toHaveTextContent(`Feeling: shame Hypothesis${about}`)
  // One without a description is told by what it is most tied to.
  pointAt(screen.getByRole('button', { name: /^Feeling: dread/ }))
  expect(box).toHaveTextContent(/^Feeling: dread Connected to shame and found out$/)
  // What is open has its card, and a part of life has its name in the sky.
  for (const other of [screen.getByRole('button', { name: /^Belief: found out/ }), screen.getByRole('button', { name: 'Work' })]) {
    pointAt(other)
    expect(box).not.toHaveClass('shown')
  }
})

test('the six parts of a life are always there, each by its name', () => {
  renderMap()
  const map = mapGroup()
  expect(map.querySelectorAll('.region')).toHaveLength(6)
  expect(within(map).getByRole('button', { name: 'Work' })).toHaveAttribute('data-area', 'work')
})

test('a region is as bright as the atlas knows it, and one with nothing known is dark', () => {
  renderMap()
  const map = mapGroup()
  const work = map.querySelector<HTMLElement>('.region[data-area="work"]')
  const self = map.querySelector<HTMLElement>('.region[data-area="self"]')
  expect(work).toHaveAttribute('data-light', 'lit')
  expect(work?.style.getPropertyValue('--light')).toBe('0.5')
  expect(self).toHaveAttribute('data-light', 'dark')
  expect(self?.style.getPropertyValue('--light')).toBe('0')
  // A dark region keeps its name: unexplored, not hidden.
  expect(self).toHaveAccessibleName('Self, nothing known yet')
})

test('a chapter can say how lit a region is in place of the document', () => {
  renderMap({ light: { work: 0.2 } })
  expect(mapGroup().querySelector<HTMLElement>('.region[data-area="work"]')?.style.getPropertyValue('--light')).toBe('0.2')
})

test('landmarks are selected by click, and a click on the background clears the selection', () => {
  const { onSelectNode } = renderMap({ selectedNodeId: 'dread' })
  fireEvent.click(screen.getByRole('button', { name: /shame/ }))
  fireEvent.click(mapGroup())
  expect(onSelectNode.mock.calls).toEqual([['shame'], [null]])
  expect(screen.getByRole('button', { name: /dread/ })).toHaveAttribute('aria-pressed', 'true')
})

test('a key opens a rune after a drag that ended without a click, and a drag does not', () => {
  const { onSelectNode } = renderMap()
  const pointer = (type: string, x: number, buttons: number) =>
    fireEvent(
      mapGroup(),
      Object.assign(new MouseEvent(type, { clientX: x, clientY: 300, buttons, bubbles: true }), { pointerId: 1, pointerType: 'mouse' }),
    )
  mapGroup().setPointerCapture = () => undefined
  const drag = () => {
    pointer('pointerdown', 300, 1)
    pointer('pointermove', 360, 1)
    pointer('pointerup', 360, 0)
  }
  const rune = screen.getByRole('button', { name: /shame/ })
  drag()
  fireEvent.click(rune, { detail: 1 })
  expect(onSelectNode).not.toHaveBeenCalled()
  drag()
  // A browser says 0 for a click that came from a key.
  fireEvent.click(rune, { detail: 0 })
  expect(onSelectNode).toHaveBeenCalledWith('shame')
})

test('relationships are hidden until a landmark is selected', () => {
  const lines = [{ edgeId: 'e1', type: 'LED_TO', otherId: 'shame', isHypothesis: true }]
  renderMap({ lines })
  expect(screen.queryByRole('button', { name: /Relationship/ })).toBeNull()
})

test('a selected landmark shows its relationships, labelled, and they can be picked', () => {
  const lines = [
    { edgeId: 'e1', type: 'LED_TO', otherId: 'shame', isHypothesis: true },
    { edgeId: 'e2', type: 'CONFLICTS_WITH', otherId: 'found out', isHypothesis: false },
  ]
  const { onSelectEdge } = renderMap({ lines, selectedNodeId: 'dread' })
  const hypothesis = screen.getByRole('button', { name: 'Relationship: dread led to shame (hypothesis)' })
  const tension = screen.getByRole('button', { name: 'Relationship: dread conflicts with found out' })
  expect(hypothesis.closest('.strand')).toHaveClass('hypothesis')
  expect(tension.closest('.strand')).toHaveClass('tension')
  // A hypothesis strand carries a visible label on the map.
  expect(within(hypothesis).getByText('Hypothesis')).toHaveClass('strand-tag')
  expect(within(tension).queryByText('Hypothesis')).toBeNull()
  fireEvent.click(hypothesis)
  fireEvent.click(tension)
  expect(onSelectEdge.mock.calls).toEqual([['e1'], ['e2']])
})

test('hidden landmarks are not drawn, and neither are relationships to them', () => {
  const lines = [{ edgeId: 'e1', type: 'LED_TO', otherId: 'shame', isHypothesis: false }]
  renderMap({ hiddenIds: new Set(['shame']), lines, selectedNodeId: 'dread' })
  expect(screen.queryByRole('button', { name: /shame/ })).toBeNull()
  expect(screen.getAllByRole('button', { name: /^(Feeling|Belief):/ })).toHaveLength(2)
})

test('a framework switched on shows its own names beside the plain ones, and off again takes them away', async () => {
  const frameworks = [
    { key: 'cbt', name: 'Cognitive behavioural therapy', terms: [{ node_type: 'feeling', term: 'Emotion' }] },
    { key: 'nvc', name: 'Nonviolent communication', terms: [{ node_type: 'need', term: 'Need' }] },
  ]
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname
      const body = path.endsWith('/map')
        ? { ...MAP, landmarks: [landmark('a'), landmark('b', { type: 'person' })] }
        : path.endsWith('/overlays')
          ? { frameworks }
          : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: /^Filters/ }))
  const types = screen.getByRole('group', { name: 'Filter by type' })
  const lenses = await screen.findByRole('group', { name: 'Framework terms' })
  const cbt = within(lenses).getByRole('button', { name: 'Cognitive behavioural therapy' })
  // Plain language until a framework is switched on.
  expect(cbt).toHaveAttribute('aria-pressed', 'false')
  expect(within(types).getAllByRole('button').map((button) => button.textContent)).toEqual(['Person', 'Feeling'])

  fireEvent.click(cbt)
  expect(cbt).toHaveAttribute('aria-pressed', 'true')
  expect(within(types).getAllByRole('button').map((button) => button.textContent)).toEqual([
    'Person',
    'Feeling · Emotion',
  ])

  fireEvent.click(cbt)
  expect(within(types).getAllByRole('button').map((button) => button.textContent)).toEqual(['Person', 'Feeling'])
  vi.unstubAllGlobals()
})

test('the map page lists filters, with every type on the map in one row', async () => {
  const marks = [
    landmark('a'),
    landmark('b', { type: 'person' }),
    landmark('c', { type: 'need' }),
    landmark('d', { type: 'blind_spot' }),
  ]
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const body = request.url.endsWith('/map') ? { ...MAP, landmarks: marks } : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: /^Filters/ }))
  const types = screen.getByRole('group', { name: 'Filter by type' })
  // Nothing is folded away under "More types" (D-132).
  expect(within(types).getAllByRole('button').map((button) => button.textContent)).toEqual([
    'Person',
    'Feeling',
    'Need',
    'Blind spot',
  ])
  fireEvent.click(within(types).getByRole('button', { name: 'Need' }))
  expect(screen.getByTestId('map-count')).toHaveTextContent('1 of 4 concepts')
  const noticed = screen.getByRole('group', { name: 'Filter by who noticed it' })
  expect(within(noticed).getByRole('button', { name: 'Anyone' })).toHaveAttribute('aria-pressed', 'true')
  vi.unstubAllGlobals()
})

test('every row of filters says what it is when its name is pointed at', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const body = request.url.endsWith('/map') ? { ...MAP, landmarks: [landmark('a')] } : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: /^Filters/ }))
  const filters = screen.getByRole('region', { name: 'Filters' })
  const tips = within(filters).getAllByRole('tooltip', { hidden: true })
  // Type, Connections, Noticed by and Source are always there.
  expect(tips.length).toBeGreaterThanOrEqual(4)
  for (const tip of tips) {
    expect(tip.textContent?.length).toBeGreaterThan(20)
    // The name it explains can be reached by keyboard and is described by it.
    expect(tip.parentElement).toHaveAttribute('tabindex', '0')
    expect(tip.parentElement).toHaveAttribute('aria-describedby', tip.id)
  }
  expect(screen.getByRole('searchbox', { name: 'Search the atlas' })).toBeInTheDocument()
  vi.unstubAllGlobals()
})

test('what is chosen opens on the right, and Back and Escape return to the view before', async () => {
  const evidence: Evidence = {
    target_kind: 'node',
    target_id: 'a',
    title: 'a',
    status: 'stated',
    status_line: 'Stated: you have said this yourself.',
    is_hypothesis: false,
    items: [],
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const body =
        path === '/map'
          ? { ...MAP, landmarks: [landmark('a'), landmark('b', { x: 340, y: 380 })] }
          : path === '/nodes/a'
            ? { ...NODE, id: 'a', name: 'a', life_area: 'work', relationships: [] }
            : path === '/nodes/a/evidence'
              ? evidence
              : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  const { container } = render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  const parts = await screen.findByRole('list', { name: 'Parts of your life' })
  const crumbs = screen.getByRole('navigation', { name: 'Where you are' })
  // Nothing has been pressed, so there is nowhere to go back to.
  expect(screen.queryByRole('button', { name: /^Back/ })).toBeNull()

  fireEvent.click(within(parts).getByRole('button', { name: /Work/ }))
  expect(within(crumbs).getByRole('button', { name: 'Work' })).toHaveAttribute('aria-current', 'location')
  fireEvent.click(screen.getByRole('button', { name: /^Feeling: a / }))
  // The card is there with the click, so the sky makes room for it once (D-156).
  expect(screen.getByRole('complementary', { name: 'Evidence' })).toHaveAttribute('aria-busy', 'true')
  await waitFor(() => expect(screen.getByRole('complementary', { name: 'Evidence' })).not.toHaveAttribute('aria-busy'))
  const card = screen.getByRole('complementary', { name: 'Evidence' })
  // The card is in its own panel on the right. The list on the left stays as it was.
  expect(container.querySelector('.map-detail')).toContainElement(card)
  expect(container.querySelector('.map-side')).not.toContainElement(card)
  expect(screen.getByRole('region', { name: 'On their own' })).toBeInTheDocument()

  // One step back: the rune is put down and the part of life is still open.
  fireEvent.click(screen.getByRole('button', { name: /^Back/ }))
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Evidence' })).toBeNull())
  expect(within(crumbs).getByRole('button', { name: 'Work' })).toHaveAttribute('aria-current', 'location')
  // Escape is the same step, and the last one leaves nothing to go back to.
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(within(crumbs).getByRole('button', { name: 'Universe' })).toHaveAttribute('aria-current', 'location')
  expect(screen.queryByRole('button', { name: /^Back/ })).toBeNull()
  // Escape in the search box belongs to the box.
  fireEvent.click(within(screen.getByRole('list', { name: 'Parts of your life' })).getByRole('button', { name: /Work/ }))
  fireEvent.keyDown(screen.getByRole('searchbox', { name: 'Search the atlas' }), { key: 'Escape' })
  expect(screen.getByRole('button', { name: /^Back/ })).toBeInTheDocument()
  vi.unstubAllGlobals()
})

test('a node in the address is selected when the map opens', async () => {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(path)
      const body = path === '/map' ? { ...MAP, landmarks: [landmark('a')] } : path === '/sources' ? [] : null
      return new Response(JSON.stringify(body ?? { error: { code: 'not_found', message: '' } }), {
        status: body ? 200 : 404,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  render(
    <MemoryRouter initialEntries={['/atlas?node=a']}>
      <MapPage />
    </MemoryRouter>,
  )
  await waitFor(() => expect(asked).toContain('/nodes/a'))
  vi.unstubAllGlobals()
})

test('filters by type, by who noticed it and by source', () => {
  const marks = [
    landmark('a'),
    landmark('b', { type: 'belief', noticed_by: ['therapist'], source_ids: ['s2'] }),
    landmark('c', { noticed_by: ['ai'], source_ids: ['s1', 's2'] }),
    landmark('me', { type: 'person', is_self: true, noticed_by: [], source_ids: [] }),
  ]
  const none = {
    types: new Set<never>(),
    noticed: new Set<never>(),
    sourceId: '',
    times: new Set<string>(),
    categories: new Set<string>(),
    everything: false,
  }
  expect(hiddenLandmarks(marks, none)).toEqual(new Set())
  expect(hiddenLandmarks(marks, { ...none, types: new Set(['belief']) })).toEqual(new Set(['a', 'c']))
  expect(hiddenLandmarks(marks, { ...none, noticed: new Set(['ai', 'therapist']) })).toEqual(new Set(['a']))
  expect(hiddenLandmarks(marks, { ...none, sourceId: 's2' })).toEqual(new Set(['a']))
})

test('size grows with evidence, a rune fades with age, and every type has its own', () => {
  const size = (evidence_count: number) => glyphRadius({ mark: landmark('a', { evidence_count }) }, false)
  expect(size(4)).toBeGreaterThan(size(2))
  expect(size(10_000)).toBe(size(1_000))
  const newest = Date.parse('2026-03-01T00:00:00Z')
  expect(fadeOf('2026-03-01T00:00:00Z', newest)).toBe(0)
  expect(fadeOf('2026-01-30T00:00:00Z', newest)).toBeCloseTo(0.25)
  expect(fadeOf('2025-01-01T00:00:00Z', newest)).toBe(1)
  expect(fadeOf(null, newest)).toBe(1)
  expect(new Set(NODE_TYPES.map((type) => GLYPHS[type])).size).toBe(NODE_TYPES.length)
  expect(typeColour('person')).toBe('#FF9B85')
  expect(typeColour('need')).toBe(typeColour('blind_spot'))
})

function quote(id: string, more: Partial<EvidenceItem> = {}): EvidenceItem {
  return {
    id,
    stance: 'supports',
    basis: 'explicit',
    statement_id: `st-${id}`,
    quote: 'I felt dread for days before it',
    text: 'I felt dread for days before my review.',
    kind: 'feeling',
    speaker_role: 'self',
    said_at: '2026-01-12T10:00:30Z',
    start_ms: 95_000,
    end_ms: 99_000,
    segment_id: 'seg1',
    source_id: 'src1',
    source_title: 'Invented session',
    source_kind: 'therapy_session',
    source_occurred_at: '2026-01-12T10:00:00Z',
    audio_media_id: 'media1',
    chapters: [],
    ...more,
  }
}

function renderPanel(evidence: Evidence, node: NodeDetail | null) {
  const handlers = { onSelectNode: vi.fn(), onPoint: vi.fn(), onClose: vi.fn(), onApplied: vi.fn() }
  render(
    <MemoryRouter>
      <EvidencePanel node={node} evidence={evidence} landmarks={[]} {...handlers} />
    </MemoryRouter>,
  )
  return handlers
}

const NODE: NodeDetail = {
  id: 'shame',
  type: 'feeling',
  kind: null,
  name: 'shame',
  description: null,
  attributes: {},
  labels: {},
  aliases: [],
  life_area: 'family',
  also_in: [],
  chapters: [],
  placed_by: 'none',
  evidence_count: 2,
  first_seen_at: '2026-01-12T10:00:00Z',
  last_seen_at: '2026-01-19T10:00:00Z',
  is_self: false,
  ...HYPOTHESIS,
  noticed_by: ['ai'],
  relationships: [
    {
      edge_id: 'e1',
      type: 'OCCURRED_IN',
      direction: 'out',
      status: 'hypothesis',
      status_line: 'Hypothesis: nobody has said this directly.',
      is_hypothesis: true,
      evidence_count: 1,
      valid_from: null,
      valid_to: null,
      chapters: [],
      crosses: false,
      other_chapters: [],
      other: { id: 'dinner', type: 'event', kind: null, name: 'The dinner', status: 'stated', status_line: 's', is_hypothesis: false, labels: {} },
    },
  ],
}

test('a hypothesis always shows its label in the panel', () => {
  renderPanel(
    { target_kind: 'node', target_id: 'shame', title: 'shame', ...HYPOTHESIS, items: [quote('1', { basis: 'implied' })] },
    NODE,
  )
  expect(screen.getByTestId('status-line')).toHaveTextContent('Hypothesis: nobody has said this directly.')
  expect(screen.getByTestId('status-line')).toHaveClass('hypothesis')
  expect(screen.getByText('Inferred')).toBeInTheDocument()
  expect(screen.getByText('Implied')).toBeInTheDocument()
  const related = screen.getByRole('region', { name: 'Related Runes' })
  expect(within(related).getByText('When it showed up')).toBeInTheDocument()
  expect(within(related).getByText('Hypothesis')).toBeInTheDocument()
})

test('every quote shows who said it, when, where, its stance and its basis', () => {
  const handlers = renderPanel(
    {
      target_kind: 'node',
      target_id: 'belief',
      title: 'I am not good enough',
      status: 'stated',
      status_line: 'Stated: you have said this yourself.',
      is_hypothesis: false,
      items: [
        quote('1'),
        quote('2', { stance: 'contradicts', quote: 'I am good at my job', speaker_role: 'therapist', audio_media_id: null }),
      ],
    },
    { ...NODE, status: 'stated', is_hypothesis: false, status_line: 'Stated: you have said this yourself.' },
  )
  const [first, second, ...rest] = within(screen.getByRole('region', { name: 'Quotes' })).getAllByRole('listitem')
  if (!first || !second) throw new Error('expected two quotes')
  expect(rest).toHaveLength(0)
  expect(first).toHaveTextContent('“I felt dread for days before it”')
  expect(first).toHaveTextContent('Me')
  expect(first).toHaveTextContent('Invented session')
  expect(first).toHaveTextContent('Supports')
  expect(first).toHaveTextContent('Said directly')
  expect(within(first).getByRole('button', { name: 'Play from 1:35' })).toBeInTheDocument()
  expect(within(first).getByRole('link', { name: 'Open in transcript' })).toHaveAttribute(
    'href',
    '/sources/src1?quote=st-1#segment-seg1',
  )
  expect(second).toHaveTextContent('Contradicts')
  expect(second).toHaveTextContent('My therapist')
  // A written source has no recording to play.
  expect(within(second).queryByRole('button', { name: /Play/ })).toBeNull()
  expect(screen.getByTestId('status-line')).not.toHaveClass('hypothesis')

  // Resting on a related rune lights it in the sky; pressing it goes there and lets go.
  const dinner = screen.getByRole('button', { name: /The dinner/ })
  fireEvent.pointerEnter(dinner)
  expect(handlers.onPoint).toHaveBeenLastCalledWith('dinner')
  fireEvent.click(dinner)
  expect(handlers.onPoint).toHaveBeenLastCalledWith(null)
  expect(handlers.onSelectNode).toHaveBeenCalledWith('dinner')
})

test('a relationship can be shown on its own', () => {
  renderPanel(
    { target_kind: 'edge', target_id: 'e1', title: 'dread led to going quiet', ...HYPOTHESIS, items: [] },
    null,
  )
  expect(screen.getByRole('heading', { name: 'dread led to going quiet' })).toBeInTheDocument()
  expect(screen.getByText('Relationship')).toBeInTheDocument()
  expect(screen.getByTestId('status-line')).toHaveClass('hypothesis')
})

test('quotes are listed newest first, with the type and life area above the name', () => {
  renderPanel(
    {
      target_kind: 'node',
      target_id: 'shame',
      title: 'shame',
      ...HYPOTHESIS,
      items: [
        quote('old', { quote: 'the first time', said_at: '2026-01-12T10:00:30Z', source_title: 'Session one' }),
        quote('new', { quote: 'the latest time', said_at: '2026-01-19T10:05:00Z', source_title: 'Session two', source_id: 'src2' }),
      ],
    },
    NODE,
  )
  const items = within(screen.getByRole('region', { name: 'Quotes' })).getAllByRole('listitem')
  expect(items.map((item) => item.querySelector('blockquote')?.textContent)).toEqual([
    '“the latest time”',
    '“the first time”',
  ])
  expect(screen.getByText(/Feeling · Family/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Order of the quotes'), { target: { value: 'oldest' } })
  const turned = within(screen.getByRole('region', { name: 'Quotes' })).getAllByRole('listitem')
  expect(turned[0]).toHaveTextContent('the first time')
  expect(screen.getByText('across 2 sources')).toBeInTheDocument()
})

test('quotes come a page at a time, and one kind of source at a time', () => {
  const items = Array.from({ length: 7 }, (_, i) =>
    quote(String(i), {
      quote: `line ${i}`,
      said_at: `2026-01-0${i + 1}T10:00:00Z`,
      source_kind: i === 0 ? 'journal' : 'therapy_session',
    }),
  )
  renderPanel({ target_kind: 'node', target_id: 'shame', title: 'shame', ...HYPOTHESIS, items }, NODE)
  const quotes = within(screen.getByRole('region', { name: 'Quotes' }))
  expect(quotes.getAllByRole('listitem')).toHaveLength(5)
  expect(quotes.getByText('1 of 2')).toBeInTheDocument()
  fireEvent.click(quotes.getByRole('button', { name: 'Next page of quotes' }))
  expect(quotes.getAllByRole('listitem').map((item) => item.querySelector('blockquote')?.textContent)).toEqual([
    '“line 1”',
    '“line 0”',
  ])
  fireEvent.change(quotes.getByLabelText('Where the quotes are from'), { target: { value: 'journal' } })
  expect(quotes.getAllByRole('listitem')).toHaveLength(1)
  expect(quotes.queryByText(/ of /)).toBeNull()
  fireEvent.click(quotes.getByRole('button', { name: /^Quotes/ }))
  expect(quotes.queryAllByRole('listitem')).toHaveLength(0)
  localStorage.clear()
})

test('a quote can be taken to Ljós', () => {
  const ask = vi.fn()
  render(
    <MemoryRouter>
      <AskContext value={ask}>
        <EvidencePanel
          node={NODE}
          evidence={{ target_kind: 'node', target_id: 'shame', title: 'shame', ...HYPOTHESIS, items: [quote('1')] }}
          landmarks={[]}
          onSelectNode={vi.fn()}
          onClose={vi.fn()}
          onApplied={vi.fn()}
        />
      </AskContext>
    </MemoryRouter>,
  )
  fireEvent.click(nth(screen.getAllByRole('button', { name: 'Ask Ljós: this quote' }), 0))
  expect(ask).toHaveBeenCalledWith({
    kind: 'statement',
    id: 'st-1',
    name: '“I felt dread for days before it”',
    sure: null,
  })
})

test('Escape closes the edit form before it closes the card', () => {
  const card = vi.fn()
  document.addEventListener('keydown', card)
  renderPanel({ target_kind: 'node', target_id: 'shame', title: 'shame', ...HYPOTHESIS, items: [] }, NODE)
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const name = screen.getByLabelText('Name')
  fireEvent.keyDown(name, { key: 'Escape' })
  expect(screen.queryByLabelText('Name')).toBeNull()
  expect(card).not.toHaveBeenCalled()
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(card).toHaveBeenCalledTimes(1)
  document.removeEventListener('keydown', card)
})

/** The item at `index`, or a failed test. */
function nth<T>(list: readonly T[], index: number): T {
  const item = list[index]
  if (item === undefined) throw new Error(`nothing at ${index}`)
  return item
}

/** Answers each request in turn: the change is queued, then the job is polled. */
function stubJobs(answers: [number, unknown][]) {
  const calls: Request[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      // The panel also reads what is flagged for therapy; that is no part of the change.
      if (request.url.endsWith('/therapy/flags')) {
        return new Response(JSON.stringify({ flags: [] }), { status: 200, headers: { 'content-type': 'application/json' } })
      }
      calls.push(request.clone())
      const [status, body] = nth(answers, Math.min(calls.length - 1, answers.length - 1))
      return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    }),
  )
  return calls
}

const SHAME_EVIDENCE: Evidence = {
  target_kind: 'node',
  target_id: 'shame',
  title: 'shame',
  ...HYPOTHESIS,
  items: [quote('1'), quote('2')],
}

test('deleting a concept waits for the worker, then reports it left the map', async () => {
  const calls = stubJobs([
    [202, { id: 'job1', status: 'queued', error: null }],
    [200, { id: 'job1', status: 'succeeded', error: null }],
  ])
  const handlers = renderPanel(SHAME_EVIDENCE, NODE)
  const controls = screen.getByRole('region', { name: 'Change this' })
  fireEvent.click(within(controls).getByRole('button', { name: 'Delete' }))
  expect(within(controls).getByText(/with its 1 relationship\./)).toBeInTheDocument()
  fireEvent.change(within(controls).getByRole('combobox'), { target: { value: 'duplicate' } })
  fireEvent.click(nth(within(controls).getAllByRole('button', { name: 'Delete' }), 1))
  await vi.waitFor(() => expect(handlers.onApplied).toHaveBeenCalledWith(true), { timeout: 2000 })
  expect(nth(calls, 0).method).toBe('DELETE')
  expect(nth(calls, 0).url).toContain('/api/v1/nodes/shame?reason=duplicate')
  expect(nth(calls, 1).url).toContain('/api/v1/jobs/job1')
  vi.unstubAllGlobals()
})

test('an edit that would remove relationships asks first, then sends the confirmation', async () => {
  const calls = stubJobs([
    [422, { error: { code: 'relationships_would_go', message: 'This removes 1 relationship.', keys: ['e1'] } }],
    [202, { id: 'job2', status: 'queued', error: null }],
    [200, { id: 'job2', status: 'succeeded', error: null }],
  ])
  const handlers = renderPanel(SHAME_EVIDENCE, NODE)
  const controls = screen.getByRole('region', { name: 'Change this' })
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const form = within(controls).getByRole('form', { name: 'Edit this concept' })
  fireEvent.change(within(form).getByLabelText('Type'), { target: { value: 'need' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
  fireEvent.click(await within(form).findByRole('button', { name: 'Change it anyway' }))
  await vi.waitFor(() => expect(handlers.onApplied).toHaveBeenCalledWith(false), { timeout: 2000 })
  expect(await nth(calls, 0).json()).toMatchObject({ changes: { type: 'need' }, confirm: false })
  expect(await nth(calls, 1).json()).toMatchObject({ changes: { type: 'need' }, confirm: true })
  vi.unstubAllGlobals()
})

test('a quote can be removed on its own', async () => {
  const calls = stubJobs([
    [202, { id: 'job3', status: 'queued', error: null }],
    [200, { id: 'job3', status: 'succeeded', error: null }],
  ])
  const handlers = renderPanel(SHAME_EVIDENCE, NODE)
  fireEvent.click(nth(screen.getAllByRole('button', { name: 'Remove this quote' }), 0))
  await vi.waitFor(() => expect(handlers.onApplied).toHaveBeenCalledWith(false), { timeout: 2000 })
  expect(nth(calls, 0).method).toBe('DELETE')
  expect(nth(calls, 0).url).toMatch(/\/api\/v1\/evidence\/\d$/)
  vi.unstubAllGlobals()
})

test('arriving from a commit, the map waits for the worker and then loads again', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  let status = 'processing'
  let maps = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      let body: unknown = []
      if (path === '/map') {
        maps += 1
        body = { ...MAP, landmarks: status === 'ready' ? [landmark('a')] : [] }
      } else if (path === '/sources/s1') body = { id: 's1', status }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(
    <MemoryRouter initialEntries={['/atlas?arriving=s1']}>
      <MapPage />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('status')).toHaveTextContent('Ljós is placing what you told him in your atlas.')
  expect(screen.queryByText(/Your universe begins here/)).toBeNull()
  await vi.advanceTimersByTimeAsync(2_100)
  expect(screen.getByRole('status')).toBeInTheDocument()
  expect(maps).toBe(1)
  status = 'ready'
  await vi.advanceTimersByTimeAsync(2_100)
  await waitFor(() => expect(screen.queryByRole('status')).toBeNull())
  await waitFor(() => expect(maps).toBe(2))
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('under a page the atlas is not a second main part, even while it is still loading', async () => {
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
  const { rerender } = render(<MapPage away />, { wrapper: MemoryRouter })
  expect(screen.queryByRole('main')).toBeNull()
  rerender(<MapPage />)
  expect(screen.getByRole('main')).toHaveAttribute('aria-busy', 'true')
  vi.unstubAllGlobals()
})

test('after everything is deleted the atlas is read again, says so, and offers the two ways to begin', async () => {
  const empty = withConstellations({ ...MAP, landmarks: [], links: [], territories: [], routes: [], markers: [] })
  const full = withConstellations({ ...empty, landmarks: [landmark('dread')] })
  let maps = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      const body = pathname.endsWith('/map') ? (maps++ === 0 ? full : empty) : pathname.endsWith('/overlays') ? { frameworks: [] } : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  const onTalk = vi.fn()
  const onAdd = vi.fn()
  function Away() {
    const navigate = useNavigate()
    return <button onClick={() => navigate('/atlas', { state: { emptied: true } })}>gone</button>
  }
  render(
    <MemoryRouter initialEntries={['/atlas']}>
      <Away />
      <MapPage onTalk={onTalk} onAdd={onAdd} />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('button', { name: /dread/ })).toBeInTheDocument()
  expect(screen.queryByText('Your universe begins here')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'gone' }))
  expect(await screen.findByRole('heading', { name: 'Your universe begins here' })).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('Everything is deleted.')
  fireEvent.click(screen.getByRole('button', { name: 'Say hello to Ljós' }))
  fireEvent.click(screen.getByRole('button', { name: 'Add something yourself' }))
  expect([onTalk.mock.calls.length, onAdd.mock.calls.length]).toEqual([1, 1])
})
