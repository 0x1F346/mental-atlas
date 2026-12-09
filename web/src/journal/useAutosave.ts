import { useCallback, useEffect, useRef, useState } from 'react'

export type SaveState = 'saved' | 'waiting' | 'saving' | 'failed'

/** How long after the last keystroke a draft is saved. */
export const SAVE_DELAY_MS = 800
/** How long after a failed save the next try is made. */
export const RETRY_DELAY_MS = 5000

/**
 * Keeps a value saved as it changes: a short pause after the last change, one save at a
 * time, and another try after a failure.
 */
class Autosaver<T> {
  save: (value: T) => Promise<void>
  onState: (state: SaveState) => void
  private pending: { value: T } | null = null
  private running: Promise<boolean> | null = null
  private timer: ReturnType<typeof setTimeout> | undefined
  private stopped = false

  constructor(save: (value: T) => Promise<void>, onState: (state: SaveState) => void) {
    this.save = save
    this.onState = onState
  }

  change = (value: T) => {
    this.pending = { value }
    if (!this.running) this.onState('waiting')
    this.later(SAVE_DELAY_MS)
  }

  /** Save at once. Resolves to whether everything is now saved. */
  flush = (): Promise<boolean> => {
    clearTimeout(this.timer)
    if (this.running) return this.running.then(() => this.flush())
    if (!this.pending) return Promise.resolve(true)
    const run = this.run()
    this.running = run
    void run.finally(() => {
      this.running = null
    })
    return run
  }

  /** Forget anything unsaved, when the draft itself is gone. */
  drop = () => {
    this.pending = null
    clearTimeout(this.timer)
  }

  /** The editor is gone. A save already on its way finishes; nothing is tried after it. */
  stop() {
    this.stopped = true
    clearTimeout(this.timer)
    this.onState = () => {}
  }

  private later(ms: number) {
    clearTimeout(this.timer)
    // A save that fails after the stop must not arm another try: it would go on for
    // as long as the tab is open, against a draft that may be sent or discarded by now.
    if (this.stopped) return
    this.timer = setTimeout(() => void this.flush(), ms)
  }

  private async run(): Promise<boolean> {
    while (this.pending) {
      const next = this.pending
      this.pending = null
      this.onState('saving')
      try {
        await this.save(next.value)
      } catch {
        // Keep the newest text for the next try; an older one is already superseded.
        this.pending ??= next
        this.onState('failed')
        this.later(RETRY_DELAY_MS)
        return false
      }
    }
    this.onState('saved')
    return true
  }
}

/**
 * Autosave for one draft. `change` takes the draft as it now stands; `flush` saves at
 * once. Whatever is unsaved when the page is left is sent on the way out.
 */
export function useAutosave<T>(save: (value: T) => Promise<void>) {
  const [state, setState] = useState<SaveState>('saved')
  const latest = useRef(save)
  const saver = useRef<Autosaver<T> | null>(null)
  useEffect(() => {
    latest.current = save
  }, [save])

  // Made when first needed, not in an effect: a change that arrives before the effects
  // have run must still be saved.
  const current = useCallback(() => {
    saver.current ??= new Autosaver<T>((value) => latest.current(value), setState)
    return saver.current
  }, [])

  useEffect(() => {
    const made = current()
    const leave = () => void made.flush()
    window.addEventListener('pagehide', leave)
    return () => {
      window.removeEventListener('pagehide', leave)
      void made.flush()
      made.stop()
      saver.current = null
    }
  }, [current])

  const change = useCallback((value: T) => current().change(value), [current])
  const flush = useCallback(() => current().flush(), [current])
  const drop = useCallback(() => saver.current?.drop(), [])
  return { state, change, flush, drop }
}
