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

beforeEach(() => {
  vi.useFakeTimers()
  SilentContext.made = []
  vi.stubGlobal('AudioContext', SilentContext)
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

test('a recording that plays is heard on its own, and the music comes back after it', () => {
  render(
    <MusicProvider>
      <MusicButton />
      <audio data-testid="quote" />
    </MusicProvider>,
  )
  fireEvent.click(button())
  fireEvent.play(screen.getByTestId('quote'))
  expect(context().loud).toBe(0)
  fireEvent.pause(screen.getByTestId('quote'))
  expect(context().loud).toBeGreaterThan(0)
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

test('it stops when nobody is signed in any more', async () => {
  vi.useRealTimers()
  let signedIn = true
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      if (pathname.endsWith('/logout')) signedIn = false
      const body = !signedIn
        ? { error: { code: 'not_signed_in', message: '' } }
        : pathname.endsWith('/auth/me')
          ? { id: 'u1', email: 'owner@example.com', csrf_token: 't' }
          : pathname.endsWith('/map')
            ? mapOf([])
            : pathname.endsWith('/overlays')
              ? { frameworks: [] }
              : []
      return new Response(JSON.stringify(body), { status: signedIn ? 200 : 401, headers: { 'content-type': 'application/json' } })
    }),
  )
  window.history.pushState(null, '', '/atlas')
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Quiet music' }))
  expect(context().loud).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(context().loud).toBe(0)
  window.history.pushState(null, '', '/')
})

test('where a browser cannot make sound there is no button', () => {
  vi.stubGlobal('AudioContext', undefined)
  render(
    <MusicProvider>
      <MusicButton />
    </MusicProvider>,
  )
  expect(screen.queryByRole('button')).toBeNull()
})
