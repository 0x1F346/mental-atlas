import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import App from '../App'
import { mapOf } from '../map/testMap'
import { useQuiet } from './context'
import { Drone } from './drone'
import { MusicButton, MusicProvider } from './Music'
import { ROOT, score, type Note } from './score'

function numbers(seed: number): () => number {
  let state = seed
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0
    return state / 4294967296
  }
}

function hear(seed: number, seconds: number): Note[] {
  const notes: Note[] = []
  for (const note of score(numbers(seed))) {
    if (note.at > seconds) break
    notes.push(note)
  }
  return notes
}

test('the music is handed over in order, never falls silent, and never hurries', () => {
  for (const seed of [1, 2, 3, 4, 5]) {
    const notes = hear(seed, 1200)
    notes.slice(1).forEach((note, index) => expect(note.at).toBeGreaterThanOrEqual(notes[index]?.at ?? 0))
    const pads = notes.filter((note) => note.kind === 'pad')
    for (let second = 5; second < 1190; second += 1) {
      const sounding = pads.filter((note) => note.at <= second && note.at + note.lasts > second)
      expect(sounding.length, `at ${second}`).toBeGreaterThan(0)
      expect(sounding.length, `at ${second}`).toBeLessThanOrEqual(12)
    }
    const bells = notes.filter((note) => note.kind === 'bell')
    expect(bells.length).toBeGreaterThan(30)
    expect(bells.length).toBeLessThan(130)
  }
})

test('every note belongs to one scale over the held note, and none is shrill', () => {
  const scale = new Set([0, 2, 4, 5, 7, 9, 11])
  for (const note of hear(9, 2400)) {
    const semitones = Math.round(12 * Math.log2(note.hz / ROOT))
    expect(scale.has(semitones % 12), String(semitones)).toBe(true)
    expect(note.hz).toBeGreaterThan(ROOT)
    expect(note.hz).toBeLessThan(1200)
  }
})

test('the same chord never comes twice running, and two evenings are not alike', () => {
  expect(hear(1, 300)).toEqual(hear(1, 300))
  expect(hear(1, 300)).not.toEqual(hear(2, 300))
})

/** An audio context that makes no sound and remembers how loud it was told to be. */
class SilentContext {
  static made: SilentContext[] = []
  currentTime = 10
  sampleRate = 100
  destination = {}
  closed = false
  gains: { value: number; goals: number[] }[] = []
  constructor() {
    SilentContext.made.push(this)
  }
  private param() {
    const param = {
      value: 1,
      goals: [] as number[],
      setValueAtTime: () => param,
      linearRampToValueAtTime: () => param,
      cancelScheduledValues: () => param,
      setTargetAtTime: (goal: number) => {
        param.goals.push(goal)
        return param
      },
    }
    return param
  }
  private node() {
    const node: Record<string, unknown> = {}
    for (const name of ['frequency', 'detune', 'Q', 'pan', 'threshold', 'knee', 'ratio', 'attack', 'release']) node[name] = this.param()
    return Object.assign(node, { connect: (to: unknown) => to, disconnect: () => undefined, start: () => undefined, stop: () => undefined })
  }
  createGain() {
    const gain = this.param()
    this.gains.push(gain)
    return Object.assign(this.node(), { gain })
  }
  createOscillator = () => this.node()
  createConvolver = () => this.node()
  createBiquadFilter = () => this.node()
  createBufferSource = () => this.node()
  createStereoPanner = () => this.node()
  createDynamicsCompressor = () => this.node()
  createBuffer = (_channels: number, length: number) => ({ getChannelData: () => new Float32Array(length) })
  resume = async () => undefined
  close = async () => {
    this.closed = true
  }
  /** How loud all of it was last told to become. */
  get loud(): number | undefined {
    return this.gains[0]?.goals.at(-1)
  }
}

/** What was asked of the server to keep: the owner's choice, each time they made one. */
let kept: unknown[] = []

beforeEach(() => {
  vi.useFakeTimers()
  SilentContext.made = []
  kept = []
  vi.stubGlobal('AudioContext', SilentContext)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'PUT') kept.push(await request.json())
      return new Response(JSON.stringify({ review_modes: {}, music: true }), { headers: { 'content-type': 'application/json' } })
    }),
  )
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const context = () => {
  const made = SilentContext.made.at(-1)
  if (!made) throw new Error('nothing has sounded')
  return made
}
const button = () => screen.getByRole('button', { name: 'Quiet music' })

test('nothing sounds until it is asked for, and it goes out gently', () => {
  render(
    <MusicProvider>
      <MusicButton />
    </MusicProvider>,
  )
  expect(SilentContext.made).toHaveLength(0)
  expect(button()).toHaveAttribute('aria-pressed', 'false')
  fireEvent.click(button())
  expect(button()).toHaveAttribute('aria-pressed', 'true')
  // It begins at nothing, so that it comes in and is not switched on.
  expect(context().gains[0]?.value).toBe(0)
  expect(context().loud).toBeGreaterThan(0)
  fireEvent.click(button())
  expect(button()).toHaveAttribute('aria-pressed', 'false')
  expect(context().loud).toBe(0)
  expect(context().closed).toBe(false)
  vi.advanceTimersByTime(4000)
  expect(context().closed).toBe(true)
})

test('what the owner chooses is kept, and nothing else about their settings is touched', async () => {
  render(
    <MusicProvider>
      <MusicButton />
    </MusicProvider>,
  )
  fireEvent.click(button())
  fireEvent.click(button())
  await vi.waitFor(() => expect(kept).toHaveLength(2))
  expect(kept).toEqual([
    { music: true, review_modes: {} },
    { music: false, review_modes: {} },
  ])
})

test('turned on before anything was pressed it is on and held back, and each press asks until it is let through', () => {
  const drone = new Drone()
  let asked = 0
  let allowed = false
  // The browser holds it back until something is pressed.
  const made = vi.spyOn(SilentContext.prototype, 'createGain')
  Object.defineProperty(SilentContext.prototype, 'state', { configurable: true, writable: true, value: 'suspended' })
  try {
    drone.start()
    const held = context() as SilentContext & { state: string }
    held.resume = async () => {
      asked += 1
      if (allowed) held.state = 'running'
    }
    expect(drone.playing).toBe(true)
    // It is all there, so that the press that frees it has nothing to build.
    const built = made.mock.calls.length
    expect(built).toBeGreaterThan(0)
    // A press the browser does not count changes nothing, and is asked about.
    window.dispatchEvent(new Event('pointerdown'))
    expect(asked).toBe(1)
    expect(held.state).toBe('suspended')
    allowed = true
    window.dispatchEvent(new Event('keydown'))
    expect(asked).toBe(2)
    expect(held.state).toBe('running')
    expect(held.loud).toBeGreaterThan(0)
    // Once it is heard nothing more is asked, and nothing was built twice.
    window.dispatchEvent(new Event('keydown'))
    window.dispatchEvent(new Event('click'))
    expect(asked).toBe(2)
    expect(SilentContext.made).toHaveLength(1)
    drone.stop()
  } finally {
    made.mockRestore()
    delete (SilentContext.prototype as { state?: string }).state
  }
})

test('turned off again before anything was pressed, the first press asks for nothing', () => {
  Object.defineProperty(SilentContext.prototype, 'state', { configurable: true, writable: true, value: 'suspended' })
  try {
    const drone = new Drone()
    drone.start()
    const resume = vi.fn(async () => undefined)
    context().resume = resume
    drone.stop()
    expect(drone.playing).toBe(false)
    window.dispatchEvent(new Event('keydown'))
    expect(resume).not.toHaveBeenCalled()
  } finally {
    delete (SilentContext.prototype as { state?: string }).state
  }
})

test('away from the atlas the button is there only to turn it off', () => {
  render(
    <MusicProvider>
      <MusicButton />
      <div data-testid="bar">
        <MusicButton whilePlaying />
      </div>
    </MusicProvider>,
  )
  expect(screen.getByTestId('bar')).toBeEmptyDOMElement()
  fireEvent.click(button())
  expect(screen.getByTestId('bar').querySelector('button')).not.toBeNull()
})

test('under a recording that plays the music goes on, lower, and comes back up after it', () => {
  render(
    <MusicProvider>
      <MusicButton />
      <audio data-testid="quote" />
    </MusicProvider>,
  )
  fireEvent.click(button())
  const full = context().loud ?? 0
  expect(full).toBeGreaterThan(0)
  fireEvent.play(screen.getByTestId('quote'))
  expect(context().loud).toBeGreaterThan(0)
  expect(context().loud).toBeLessThan(full / 2)
  expect(screen.getByRole('button', { name: 'Quiet music' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.pause(screen.getByTestId('quote'))
  expect(context().loud).toBe(full)
})

test('a recording on a page that was left does not keep the music away', () => {
  const { rerender } = render(
    <MusicProvider>
      <MusicButton />
      <audio data-testid="quote" />
    </MusicProvider>,
  )
  fireEvent.click(button())
  fireEvent.play(screen.getByTestId('quote'))
  rerender(
    <MusicProvider>
      <MusicButton />
    </MusicProvider>,
  )
  vi.advanceTimersByTime(2500)
  expect(context().loud).toBeGreaterThan(0)
})

test('a microphone does not hear it', () => {
  function Microphone({ on }: { on: boolean }) {
    useQuiet(on)
    return null
  }
  const page = (on: boolean) => (
    <MusicProvider>
      <MusicButton />
      <Microphone on={on} />
    </MusicProvider>
  )
  const { rerender } = render(page(true))
  // Even turned on while something records, it waits.
  fireEvent.click(button())
  expect(context().loud).toBe(0)
  rerender(page(false))
  expect(context().loud).toBeGreaterThan(0)
})

test('it plays on for as long as it is left on', () => {
  const drone = new Drone()
  drone.start()
  const before = context().gains.length
  for (let i = 0; i < 20; i++) {
    context().currentTime += 3
    vi.advanceTimersByTime(3000)
  }
  expect(context().gains.length).toBeGreaterThan(before + 10)
  drone.stop()
  const after = context().gains.length
  context().currentTime += 60
  vi.advanceTimersByTime(60_000)
  expect(context().gains.length).toBe(after)
})

/** The app with somebody signed in. `music` is what their settings say. */
function signedInApp(music: boolean, at = '/atlas') {
  let signedIn = true
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      if (pathname.endsWith('/logout')) signedIn = false
      if (request.method === 'PUT') kept.push(await request.json())
      const body = !signedIn
        ? { error: { code: 'not_signed_in', message: '' } }
        : pathname.endsWith('/auth/me')
          ? { id: 'u1', email: 'owner@example.com', csrf_token: 't' }
          : pathname.endsWith('/settings')
            ? { review_modes: {}, music }
            : pathname.endsWith('/map')
              ? mapOf([])
              : pathname.endsWith('/overlays')
                ? { frameworks: [] }
                : []
      return new Response(JSON.stringify(body), { status: signedIn ? 200 : 401, headers: { 'content-type': 'application/json' } })
    }),
  )
  window.history.pushState(null, '', at)
  return render(<App />)
}

test('signed in, the music is on without being asked, and it stops when nobody is signed in any more', async () => {
  vi.useRealTimers()
  signedInApp(true)
  await vi.waitFor(() => expect(button()).toHaveAttribute('aria-pressed', 'true'))
  expect(context().gains[0]?.value).toBe(0)
  expect(context().loud).toBeGreaterThan(0)
  // Nobody chose anything, so nothing is written down.
  expect(kept).toEqual([])
  fireEvent.click(screen.getByRole('button', { name: 'You' }))
  fireEvent.click(screen.getByRole('button', { name: 'Log out' }))
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  // It is told to stop just after the sign-in page is drawn, not in the same moment.
  await vi.waitFor(() => expect(context().loud).toBe(0))
  window.history.pushState(null, '', '/')
})

test('for an owner who turned it off nothing sounds, until they turn it on again', async () => {
  vi.useRealTimers()
  signedInApp(false)
  expect(await screen.findByRole('button', { name: 'Quiet music' })).toHaveAttribute('aria-pressed', 'false')
  // Long enough for their settings to have been read.
  await new Promise((resolve) => setTimeout(resolve, 60))
  expect(SilentContext.made).toHaveLength(0)
  fireEvent.click(button())
  expect(context().loud).toBeGreaterThan(0)
  await vi.waitFor(() => expect(kept).toEqual([{ music: true, review_modes: {} }]))
  window.history.pushState(null, '', '/')
})

test('where the settings cannot be read, nothing sounds', async () => {
  vi.useRealTimers()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      if (pathname.endsWith('/settings')) return new Response('{}', { status: 500, headers: { 'content-type': 'application/json' } })
      const body = pathname.endsWith('/auth/me') ? { id: 'u1', email: 'owner@example.com', csrf_token: 't' } : pathname.endsWith('/map') ? mapOf([]) : pathname.endsWith('/overlays') ? { frameworks: [] } : []
      return new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })
    }),
  )
  window.history.pushState(null, '', '/atlas')
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Quiet music' })).toHaveAttribute('aria-pressed', 'false')
  await new Promise((resolve) => setTimeout(resolve, 60))
  expect(SilentContext.made).toHaveLength(0)
  window.history.pushState(null, '', '/')
})
