// The quiet music behind the app: on or off, and out of the way when something is to be heard.
import { score, type Note } from './score'
import { furnish, master, sound, type Room } from './synth'

const LOUD = 0.8
/** How long it takes to come in, to go out, and to make way for something else, in seconds. */
const FADE = { in: 5, out: 2.5, aside: 0.6 }
/** Notes are handed over this far ahead, so that a busy page is never heard as a gap. */
const AHEAD = 12
const EVERY_MS = 3_000

interface Session {
  ctx: AudioContext
  level: GainNode
  room: Room
  notes: Generator<Note, never>
  waiting: Note
  begin: number
  timer: number
}

export class Drone {
  private session: Session | null = null
  private readonly listeners = new Set<() => void>()
  /** How many things now want to be heard instead. */
  private aside = 0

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

  /** Must be called from a press: a browser lets nothing sound before one. */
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
    }
    this.session = session
    this.fill()
    this.fade(this.aside > 0 ? 0 : LOUD, FADE.in)
    void ctx.resume()
    this.tell()
  }

  stop() {
    const session = this.session
    if (!session) return
    this.fade(0, FADE.out)
    this.session = null
    window.clearInterval(session.timer)
    window.setTimeout(() => void session.ctx.close().catch(() => undefined), (FADE.out + 0.5) * 1000)
    this.tell()
  }

  /** Makes way for a recording or for something being played. Call what it returns to come back. */
  makeWay(): () => void {
    let over = false
    this.aside += 1
    this.fade(0, FADE.aside)
    return () => {
      if (over) return
      over = true
      this.aside -= 1
      if (this.aside === 0) this.fade(LOUD, FADE.in)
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
