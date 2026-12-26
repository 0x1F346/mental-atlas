// The quiet music behind the app: on or off, and out of the way when something is to be heard.
import { score, type Note } from './score'
import { furnish, master, sound, type Room } from './synth'

const LOUD = 0.8
// Under a recording that is being played: still there, and well below the voice (D-138).
const UNDER = 0.25
/** How long it takes to come in, to go out, and to make way for something else, in seconds. */
const FADE = { in: 5, out: 2.5, aside: 0.6 }
/** Notes are handed over this far ahead, so that a busy page is never heard as a gap. */
const AHEAD = 12
const EVERY_MS = 3_000

/** What a browser counts as the owner being there. Before the first of them it may let nothing sound. */
const PRESSES = ['pointerdown', 'pointerup', 'keydown', 'click'] as const

/** Calls `heard` at every press until what it returns is called. */
function onPress(heard: () => void): () => void {
  for (const press of PRESSES) window.addEventListener(press, heard, true)
  return () => {
    for (const press of PRESSES) window.removeEventListener(press, heard, true)
  }
}

interface Session {
  ctx: AudioContext
  level: GainNode
  room: Room
  notes: Generator<Note, never>
  waiting: Note
  begin: number
  timer: number
  /** Stops waiting for the press that lets it be heard. */
  unheld: () => void
}

export class Drone {
  private session: Session | null = null
  private readonly listeners = new Set<() => void>()
  /** How many things now want to be heard instead. */
  private aside = 0
  private under = 0

  static get possible(): boolean {
    return typeof AudioContext !== 'undefined'
  }

  get playing(): boolean {
    return this.session !== null
  }

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  readonly toggle = () => {
    if (this.session) this.stop()
    else this.start()
  }

  /**
   * Turns it on. Most browsers let nothing sound before the first press of a visit. Turned
   * on before one, it is on and silent, and comes in with that press. Where the browser
   * allows it, it is heard at once.
   */
  start() {
    if (this.session || !Drone.possible) return
    const ctx = new AudioContext({ latencyHint: 'playback' })
    const level = master(ctx)
    level.gain.value = 0
    const notes = score(Math.random)
    const session: Session = {
      ctx,
      level,
      room: furnish(ctx, level, Math.random),
      notes,
      waiting: notes.next().value,
      begin: ctx.currentTime + 0.3,
      timer: window.setInterval(() => this.fill(), EVERY_MS),
      unheld: () => undefined,
    }
    this.session = session
    this.fill()
    this.fade(this.wanted(), FADE.in)
    // Held back, its clock stands still, so the slow way in begins with the press that frees it.
    const ask = () => void ctx.resume().catch(() => undefined)
    ask()
    if (ctx.state === 'suspended') {
      const unheld = onPress(() => (ctx.state === 'suspended' ? ask() : unheld()))
      session.unheld = unheld
    }
    this.tell()
  }

  stop() {
    const session = this.session
    if (!session) return
    this.fade(0, FADE.out)
    this.session = null
    session.unheld()
    window.clearInterval(session.timer)
    window.setTimeout(() => void session.ctx.close().catch(() => undefined), (FADE.out + 0.5) * 1000)
    this.tell()
  }

  /** How loud it should be now: silent for a microphone, low under a recording, else as it is. */
  private wanted(): number {
    return this.aside > 0 ? 0 : this.under > 0 ? UNDER : LOUD
  }

  /** Falls silent, so that a microphone does not hear it. Call what it returns to come back. */
  makeWay(): () => void {
    let over = false
    this.aside += 1
    this.fade(0, FADE.aside)
    return () => {
      if (over) return
      over = true
      this.aside -= 1
      this.fade(this.wanted(), FADE.in)
    }
  }

  /** Goes on playing, lower, under a recording that is played. Call what it returns to come back up. */
  playUnder(): () => void {
    let over = false
    this.under += 1
    this.fade(this.wanted(), FADE.aside)
    return () => {
      if (over) return
      over = true
      this.under -= 1
      this.fade(this.wanted(), FADE.in)
    }
  }

  private fade(to: number, seconds: number) {
    if (!this.session) return
    const { ctx, level } = this.session
    const now = ctx.currentTime
    level.gain.cancelScheduledValues(now)
    level.gain.setValueAtTime(level.gain.value, now)
    // Three times the time constant is as good as there.
    level.gain.setTargetAtTime(to, now, seconds / 3)
  }

  private fill() {
    const session = this.session
    if (!session) return
    const until = session.ctx.currentTime - session.begin + AHEAD
    while (session.waiting.at < until) {
      sound(session.ctx, session.room, session.waiting, session.begin)
      session.waiting = session.notes.next().value
    }
  }

  private tell() {
    for (const listener of this.listeners) listener()
  }
}
