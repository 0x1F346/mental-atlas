import { KeepAwake } from '@capacitor-community/keep-awake'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { useQuiet } from '../sound/context'
import { inApp } from '../native/app'

export type Stage = 'idle' | 'asking' | 'recording' | 'recorded' | 'sending'

export interface Take {
  blob: Blob
  url: string
  startedAt: Date
}

/** One recording at a time: made on this device, and here until it is let go. */
export interface Recording {
  stage: Stage
  seconds: number
  take: Take | null
  error: string | null
  start: () => Promise<void>
  stop: () => void
  /** Send the take on its way and let it go. When that fails, the take is still here. */
  keep: (send: (take: Take) => Promise<void>) => Promise<void>
  /** Let the take go. */
  forget: () => void
}

// What the browser is asked to record in, best first; without a match it picks its own.
const TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm']
// How often what was heard so far is handed over, so that an hour is never held in one piece.
const SLICE_MS = 10_000
const TAKEN = 'The microphone was taken away, so the recording ended there. What was recorded until then is here.'

export function canRecord(): boolean {
  return typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
}

/** The microphone, from asking for it to a take that can be heard back. */
export function useRecording(): Recording {
  const [stage, setStage] = useState<Stage>('idle')
  const [seconds, setSeconds] = useState(0)
  const [take, setTake] = useState<Take | null>(null)
  const [error, setError] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const url = useRef<string | null>(null)
  const gone = useRef(false)
  const recording = stage === 'recording'
  useQuiet(recording || stage === 'asking')
  useAwake(recording)

  const release = useCallback(() => {
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
    recorder.current = null
  }, [])

  const drop = useCallback(() => {
    if (url.current) URL.revokeObjectURL(url.current)
    url.current = null
  }, [])

  // Going away stops the microphone and drops a take that was not kept.
  useEffect(() => {
    gone.current = false
    return () => {
      gone.current = true
      if (recorder.current && recorder.current.state !== 'inactive') {
        recorder.current.ondataavailable = null
        recorder.current.onstop = null
        recorder.current.stop()
      }
      release()
      drop()
    }
  }, [release, drop])

  useEffect(() => {
    if (!recording) return
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500)
    return () => clearInterval(timer)
  }, [recording])

  // Closing the tab would lose what was not kept: the browser asks first.
  const unkept = recording || take !== null
  useEffect(() => {
    if (!unkept) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unkept])

  const start = useCallback(async () => {
    setError(null)
    drop()
    setTake(null)
    setSeconds(0)
    setStage('asking')
    try {
      const heard = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.current = heard
      // Allowed only after the owner went away: nobody is there to stop it.
      if (gone.current) {
        release()
        return
      }
      const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type))
      const made = new MediaRecorder(heard, mimeType ? { mimeType } : undefined)
      const chunks: Blob[] = []
      const startedAt = new Date()
      made.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      made.onstop = () => {
        const blob = new Blob(chunks, { type: made.mimeType || mimeType || 'audio/webm' })
        release()
        if (blob.size === 0) {
          setError('Nothing was recorded.')
          setStage('idle')
          return
        }
        url.current = URL.createObjectURL(blob)
        setTake({ blob, url: url.current, startedAt })
        setStage('recorded')
        if (taken) setError(TAKEN)
      }
      // The microphone can be taken away: by a call, by pulling out a headset, or by a phone
      // from an app that is not on screen, which it does without a word. Going on would
      // record silence, so it ends there and says so.
      let taken = false
      const lost = () => {
        if (made.state === 'inactive') return
        taken = true
        made.stop()
      }
      for (const track of heard.getTracks()) track.addEventListener('ended', lost)
      if (inApp) {
        const hidden = () => document.visibilityState === 'hidden' && lost()
        document.addEventListener('visibilitychange', hidden)
        made.addEventListener('stop', () => document.removeEventListener('visibilitychange', hidden))
      }
      recorder.current = made
      made.start(SLICE_MS)
      setStage('recording')
    } catch {
      release()
      setError('The microphone could not be used. Check that this page is allowed to use it.')
      setStage('idle')
    }
  }, [drop, release])

  const stop = useCallback(() => recorder.current?.stop(), [])

  const forget = useCallback(() => {
    drop()
    setTake(null)
    setStage('idle')
  }, [drop])

  const keep = useCallback(
    async (send: (take: Take) => Promise<void>) => {
      if (!take) return
      setError(null)
      setStage('sending')
      try {
        await send(take)
        forget()
      } catch {
        setError('The recording could not be sent. It is still here; try again.')
        setStage('recorded')
      }
    },
    [take, forget],
  )

  return useMemo(
    () => ({ stage, seconds, take, error, start, stop, keep, forget }),
    [stage, seconds, take, error, start, stop, keep, forget],
  )
}

/** Keeps the screen on while `on`, where the browser can: a phone that locks itself
 * stops the microphone with it. */
function useAwake(on: boolean) {
  useEffect(() => {
    if (!on) return
    if (inApp) {
      void KeepAwake.keepAwake().catch(() => undefined)
      return () => void KeepAwake.allowSleep().catch(() => undefined)
    }
    if (!navigator.wakeLock) return
    let lock: WakeLockSentinel | null = null
    let over = false
    // The browser lets the lock go when the page is hidden, so it is asked for again.
    const hold = async () => {
      if (document.visibilityState !== 'visible') return
      const held = await navigator.wakeLock.request('screen').catch(() => null)
      if (over) void held?.release()
      else lock = held
    }
    void hold()
    document.addEventListener('visibilitychange', hold)
    return () => {
      over = true
      document.removeEventListener('visibilitychange', hold)
      void lock?.release()
    }
  }, [on])
}
