import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import SourcePage from './SourcePage'
import { pieceAt, pieces } from './spans'

// Invented words only.
const SOURCE = {
  id: 's1',
  kind: 'therapy_session',
  title: 'An invented session',
  occurred_at: '2026-04-02T09:00:00Z',
  status: 'ready',
  language: null,
  created_at: '2026-04-02T10:00:00Z',
  audio_media_id: 'm1',
  duration_ms: 100_000,
  stages: [],
  models: {},
}
const TRANSCRIPT = {
  source_id: 's1',
  removed_turns: 0,
  speakers: [
    { id: 'v1', label: 'speaker_0', role: 'self', method: 'model', confidence: 0.9, first_start_ms: 0 },
    { id: 'v2', label: 'speaker_1', role: 'therapist', method: 'model', confidence: 0.9, first_start_ms: 40_000 },
  ],
  segments: [
    { id: 'g1', idx: 0, speaker_id: 'v1', start_ms: 0, end_ms: 40_000, start_char: 0, end_char: 38, text: 'Invented line. I slept badly all week.' },
    { id: 'g2', idx: 1, speaker_id: 'v2', start_ms: 40_000, end_ms: 65_000, start_char: 39, end_char: 60, text: 'That sounds wearing.' },
    { id: 'g3', idx: 2, speaker_id: 'v1', start_ms: 65_000, end_ms: 100_000, start_char: 61, end_char: 70, text: 'It was.' },
  ],
}
function chip(id: string, name: string, more: object = {}) {
  return { id, type: 'feeling', kind: null, name, status: 'stated', status_line: 'You said this', is_hypothesis: false, labels: {}, ...more }
}
const DRAWN = {
  source_id: 's1',
  statements: 2,
  concepts: 2,
  relationships: 1,
  segments: [
    { segment_id: 'g1', quotes: [{ statement_id: 't1', start: 15, end: 38 }], concepts: [chip('n1', 'tiredness')] },
    {
      segment_id: 'g2',
      quotes: [{ statement_id: 't2', start: 0, end: 20 }],
      concepts: [chip('n2', 'being worn down', { status: 'hypothesis', status_line: 'A guess', is_hypothesis: true })],
    },
  ],
}

function stub(source: object = SOURCE, drawn: object = DRAWN, transcript: object = TRANSCRIPT) {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(path)
      const body =
        path === '/sources/s1'
          ? source
          : path === '/sources/s1/transcript'
            ? transcript
            : path === '/sources/s1/drawn'
              ? drawn
              : path === '/media/m1/link'
                ? { url: 'https://files.invalid/m1', mime_type: 'audio/mpeg', expires_in: 600 }
                : {}
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

function show(at = '/sources/s1') {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <div className="over">
        <Routes>
          <Route path="/sources/:sourceId" element={<SourcePage />} />
        </Routes>
      </div>
    </MemoryRouter>,
  )
}

let play: ReturnType<typeof vi.spyOn>

beforeEach(() => {
  // jsdom has no audio; the element still keeps its source and its position.
  play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
})

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('pieces cuts a line at its quotes and joins the ones that overlap', () => {
  expect(pieces('abcdefghij', [])).toEqual([{ text: 'abcdefghij', quoted: false }])
  expect(
    pieces('abcdefghij', [
      { start: 6, end: 8 },
      { start: 1, end: 4 },
      { start: 3, end: 5 },
    ]),
  ).toEqual([
    { text: 'a', quoted: false },
    { text: 'bcde', quoted: true },
    { text: 'f', quoted: false },
    { text: 'gh', quoted: true },
    { text: 'ij', quoted: false },
  ])
  const parts = pieces('abcdefghij', [{ start: 1, end: 4 }])
  expect([0, 1, 3, 4, 10].map((at) => pieceAt(parts, at))).toEqual([0, 1, 1, 2, -1])
  // A span past the end of the line is cut to it; an empty one is left out.
  expect(pieces('abc', [{ start: 2, end: 9 }, { start: 1, end: 1 }])).toEqual([
    { text: 'ab', quoted: false },
    { text: 'c', quoted: true },
  ])
})

test('a link to a quote opens the page at it, and holds it there until the owner moves', async () => {
  let resized = () => {}
  const stopped = vi.fn()
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(told: () => void) {
        resized = told
      }
      observe() {}
      disconnect = stopped
    },
  )
  // jsdom lays nothing out: every place is this far down, in a room 400 high.
  let down = 5000
  vi.spyOn(HTMLElement.prototype, 'offsetTop', 'get').mockImplementation(function (this: HTMLElement) {
    return this.id === 'opened-quote' ? down : 0
  })
  vi.spyOn(HTMLElement.prototype, 'offsetParent', 'get').mockImplementation(function (this: HTMLElement) {
    return this.closest('.over')
  })
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(400)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(40)
  stub()
  const { container } = show('/sources/s1?quote=t1#segment-g1')
  // The top of the page is not shown on the way there.
  await waitFor(() => expect(container.querySelector('main[aria-busy="true"]')).toBeInTheDocument())
  const quote = await waitFor(() => {
    const found = document.getElementById('opened-quote')
    if (!found) throw new Error('not there yet')
    return found
  })
  expect(quote).toHaveTextContent(/^I slept badly all week\.$/)
  expect(quote.closest('li')).toHaveTextContent('Opened from the atlas')
  const room = container.querySelector('.over') as HTMLElement
  expect(room.scrollTop).toBe(5000 - 180)

  // Something above it arrives and pushes it down: it is followed.
  down = 19000
  resized()
  expect(room.scrollTop).toBe(19000 - 180)
  // From the owner's own first movement the page is theirs.
  expect(stopped).not.toHaveBeenCalled()
  fireEvent.wheel(room)
  expect(stopped).toHaveBeenCalled()
})

test('a link that names a line and no quote opens at the line', async () => {
  stub()
  show('/sources/s1#segment-g3')
  expect(await screen.findByText('Opened from the atlas')).toBeInTheDocument()
  expect(document.getElementById('opened-quote')).toBeNull()
})

test('a ready session shows what was drawn: counts, marked quotes and concept chips', async () => {
  stub()
  show()

  const counts = await screen.findByTestId('drawn-counts')
  expect(counts).toHaveTextContent('5 items drawn into the atlas: 2 statements, 2 concepts, 1 relationship.')

  const first = document.getElementById('segment-g1') as HTMLElement
  expect(first.querySelector('p')).toHaveTextContent('Invented line. I slept badly all week.')
  expect(first.querySelector('mark')).toHaveTextContent(/^I slept badly all week\.$/)
  const tired = within(first).getByRole('link', { name: 'tiredness' })
  expect(tired).toHaveAttribute('href', '/atlas?node=n1')

  // A guess says that it is one, on the chip itself.
  const second = document.getElementById('segment-g2') as HTMLElement
  expect(within(second).getByRole('link', { name: /being worn down/ })).toHaveTextContent('Hypothesis')
  expect(tired).not.toHaveTextContent('Hypothesis')

  // The third line gave nothing: no mark and no chips.
  const third = document.getElementById('segment-g3') as HTMLElement
  expect(third.querySelector('mark')).toBeNull()
  expect(within(third).queryByRole('group')).toBeNull()
  // A line of the transcript is the only list item in it.
  expect(within(screen.getByRole('region', { name: 'Transcript' })).getAllByRole('listitem')).toHaveLength(3)
})

test('the recording has a timeline of who speaks, and plays from a line', async () => {
  stub()
  show()

  const timeline = await screen.findByRole('slider', { name: 'Position in the recording' })
  const turns = [...timeline.querySelectorAll('.timeline-turn')] as HTMLElement[]
  expect(turns.map((turn) => turn.className)).toEqual([
    'timeline-turn timeline-self',
    'timeline-turn timeline-therapist',
    'timeline-turn timeline-self',
  ])
  expect(turns.map((turn) => [turn.style.left, turn.style.width])).toEqual([
    ['0%', '40%'],
    ['40%', '25%'],
    ['65%', '35%'],
  ])
  expect(screen.getByTestId('player-time')).toHaveTextContent('0:00 / 1:40')

  fireEvent.click(screen.getByRole('button', { name: 'Play from 0:40' }))

  await waitFor(() => expect(play).toHaveBeenCalledTimes(1))
  const audio = document.querySelector('audio') as HTMLAudioElement
  expect(audio.src).toBe('https://files.invalid/m1')
  expect(audio.currentTime).toBe(40)
  expect(await screen.findByRole('button', { name: 'Pause' })).toBeInTheDocument()
  expect(screen.getByTestId('player-time')).toHaveTextContent('0:40 / 1:40')
  expect(timeline).toHaveAttribute('aria-valuenow', '40')

  // The link is asked for once and kept while it lasts.
  fireEvent.click(screen.getByRole('button', { name: 'Play from 1:05' }))
  await waitFor(() => expect(play).toHaveBeenCalledTimes(2))
  expect(audio.currentTime).toBe(65)
})

test('the arrow keys move along the timeline', async () => {
  const asked = stub()
  show()

  const timeline = await screen.findByRole('slider', { name: 'Position in the recording' })
  fireEvent.keyDown(timeline, { key: 'ArrowRight' })
  fireEvent.keyDown(timeline, { key: 'ArrowRight' })
  expect(screen.getByTestId('player-time')).toHaveTextContent('0:10 / 1:40')
  fireEvent.keyDown(timeline, { key: 'End' })
  expect(timeline).toHaveAttribute('aria-valuenow', '100')
  fireEvent.keyDown(timeline, { key: 'Home' })
  expect(timeline).toHaveAttribute('aria-valuenow', '0')
  // Moving while paused plays nothing and asks for no link.
  expect(play).not.toHaveBeenCalled()
  expect(asked).not.toContain('/media/m1/link')
})

test('a recording that cannot be played says so', async () => {
  stub()
  play.mockRejectedValue(new Error('no'))
  show()

  fireEvent.click(await screen.findByRole('button', { name: 'Play' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('The recording could not be played.')
  expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
})

test('a text source has no player, and its times are not buttons', async () => {
  stub({ ...SOURCE, audio_media_id: null })
  show()

  await screen.findByTestId('drawn-counts')
  expect(screen.queryByRole('slider')).toBeNull()
  expect(screen.queryByRole('button', { name: /Play/ })).toBeNull()
})

test('a source that is not ready asks for nothing drawn and shows no counts', async () => {
  const asked = stub({ ...SOURCE, status: 'needs_review' })
  show()

  await screen.findByText('Invented line. I slept badly all week.')
  expect(asked).not.toContain('/sources/s1/drawn')
  expect(screen.queryByTestId('drawn-counts')).toBeNull()
  expect(document.querySelector('mark')).toBeNull()
})

/** A long invented session: a line a minute, turn about. */
const LONG = {
  ...TRANSCRIPT,
  segments: Array.from({ length: 60 }, (_, index) => ({
    id: `l${index}`,
    idx: index,
    speaker_id: index % 2 ? 'v2' : 'v1',
    start_ms: index * 60_000,
    end_ms: (index + 1) * 60_000,
    start_char: 0,
    end_char: 9,
    text: index === 40 ? 'The invented lighthouse.' : `Invented line ${index}.`,
  })),
}
const LONG_SOURCE = { ...SOURCE, duration_ms: 3_600_000 }
const lines = () => within(screen.getByRole('region', { name: 'Transcript' })).getAllByRole('listitem')

test('a long transcript is read a part at a time, and gone to by its minutes', async () => {
  stub(LONG_SOURCE, DRAWN, LONG)
  show()
  await screen.findByText('Invented line 0.')
  expect(lines()).toHaveLength(25)
  expect(screen.getAllByText('1 of 3')).toHaveLength(2)
  fireEvent.click(screen.getAllByRole('button', { name: 'Next page of the transcript' })[0] as HTMLElement)
  expect(screen.getByText('Invented line 25.')).toBeInTheDocument()
  expect(screen.queryByText('Invented line 0.')).toBeNull()
  fireEvent.change(screen.getByLabelText('Go to'), { target: { value: '2' } })
  expect(lines()).toHaveLength(10)
  expect(screen.getByRole('option', { name: '50:00 to 60:00' })).toBeInTheDocument()
})

test('a word is looked for in all of it, and shown where it stands', async () => {
  stub(LONG_SOURCE, DRAWN, LONG)
  show()
  await screen.findByText('Invented line 0.')
  const find = screen.getByRole('searchbox', { name: 'Find in this transcript' })
  fireEvent.change(find, { target: { value: 'LIGHTHOUSE' } })
  await screen.findByText('1 line found')
  expect(lines()).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Show in the conversation' }))
  await waitFor(() => expect(lines()).toHaveLength(25))
  expect(find).toHaveValue('')
  expect(screen.getByText('The invented lighthouse.')).toBeInTheDocument()
  expect(screen.getByText('Invented line 39.')).toBeInTheDocument()
})

test('a link to a line opens the part it is in, and so does a moment of the recording', async () => {
  stub(LONG_SOURCE, DRAWN, LONG)
  show('/sources/s1#segment-l40')
  expect(await screen.findByText('Opened from the atlas')).toBeInTheDocument()
  expect(screen.getAllByText('2 of 3')).toHaveLength(2)
  const line = screen.getByRole('slider', { name: 'Position in the recording' })
  vi.spyOn(line, 'getBoundingClientRect').mockReturnValue({ left: 0, width: 100 } as DOMRect)
  fireEvent.click(line, { clientX: 95 })
  expect(await screen.findByText('Invented line 57.')).toBeInTheDocument()
  expect(screen.getByText('Invented line 57.').closest('li')).toHaveClass('heard')
})

test('the summary and what is about the source have places of their own', async () => {
  stub()
  show()
  await screen.findByRole('button', { name: 'Play' })
  expect(screen.getByRole('tab', { name: 'Transcript' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.queryByRole('button', { name: 'Retract this source' })).toBeNull()
  fireEvent.click(screen.getByRole('tab', { name: 'About this source' }))
  expect(screen.getByRole('button', { name: 'Retract this source' })).toBeInTheDocument()
  // The recording is under it still, and plays on.
  expect(screen.queryByRole('button', { name: 'Play' })).toBeNull()
  fireEvent.keyDown(screen.getByRole('tab', { name: 'About this source' }), { key: 'ArrowRight' })
  expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
})
