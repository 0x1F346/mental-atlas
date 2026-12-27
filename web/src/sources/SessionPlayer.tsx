import { useImperativeHandle, useRef, useState, type KeyboardEvent, type MouseEvent, type Ref } from 'react'

import { api, fileUrl, unwrap } from '../api/client'
import { Icon } from '../icons'
import { formatTime } from './labels'

export interface PlayerHandle {
  /** Start playing from a moment of the recording, in milliseconds. */
  playFrom: (ms: number) => void
}

export interface TimelineTurn {
  id: string
  start_ms: number
  end_ms: number
  role: 'self' | 'therapist' | 'other'
}

interface Props {
  mediaId: string
  durationMs: number
  turns: TimelineTurn[]
  /** Told where the recording is: as it plays, and at once when a moment is `chosen`. */
  onTime?: (ms: number, chosen: boolean) => void
  ref?: Ref<PlayerHandle>
}

// A signed link is short-lived; a new one is asked for a little before it would end.
const LINK_MARGIN_S = 30
const STEP_MS = 5000

/**
 * The recording of a source, with a timeline of who speaks when. The timeline is the
 * scrubber: a click, or the arrow keys, moves to that moment.
 */
export default function SessionPlayer({ mediaId, durationMs, turns, onTime, ref }: Props) {
  const audio = useRef<HTMLAudioElement>(null)
  const linkEnds = useRef(0)
  const [playing, setPlaying] = useState(false)
  const [positionMs, setPositionMs] = useState(0)
  const [failed, setFailed] = useState(false)

  async function playFrom(ms: number) {
    const element = audio.current
    if (!element) return
    const start = Math.max(0, Math.min(ms, durationMs))
    onTime?.(start, true)
    try {
      if (Date.now() / 1000 > linkEnds.current) {
        const link = unwrap(await api.GET('/api/v1/media/{media_id}/link', { params: { path: { media_id: mediaId } } }))
        element.src = fileUrl(link.url)
        linkEnds.current = Date.now() / 1000 + link.expires_in - LINK_MARGIN_S
      }
      element.currentTime = start / 1000
      setPositionMs(start)
      await element.play()
      setPlaying(true)
      setFailed(false)
    } catch {
      setPlaying(false)
      setFailed(true)
    }
  }

  useImperativeHandle(ref, () => ({ playFrom }))

  function toggle() {
    if (playing) audio.current?.pause()
    else void playFrom(positionMs)
  }

  function seekByClick(event: MouseEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    if (box.width <= 0) return
    void playFrom(((event.clientX - box.left) / box.width) * durationMs)
  }

  function seekByKey(event: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowRight: STEP_MS, ArrowLeft: -STEP_MS, PageDown: 6 * STEP_MS, PageUp: -6 * STEP_MS }[event.key]
    const to = event.key === 'Home' ? 0 : event.key === 'End' ? durationMs : step ? positionMs + step : null
    if (to === null) return
    event.preventDefault()
    const clamped = Math.max(0, Math.min(to, durationMs))
    setPositionMs(clamped)
    if (playing) void playFrom(clamped)
  }

  const share = (ms: number) => `${Math.max(0, Math.min(100, (ms / durationMs) * 100))}%`
  return (
    <section className="player" aria-label="Recording">
      <audio
        ref={audio}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(event) => {
          const ms = event.currentTarget.currentTime * 1000
          setPositionMs(ms)
          if (!event.currentTarget.paused) onTime?.(ms, false)
        }}
      />
      <div className="player-row">
        <button type="button" className="play" onClick={toggle}>
          <span className="play-dot">
            <Icon name={playing ? 'pause' : 'play'} size={14} />
          </span>
          {playing ? 'Pause' : 'Play'}
        </button>
        <span className="player-time" data-testid="player-time">
          {formatTime(positionMs)} / {formatTime(durationMs)}
        </span>
      </div>
      <div
        className="timeline"
        role="slider"
        tabIndex={0}
        aria-label="Position in the recording"
        aria-valuemin={0}
        aria-valuemax={Math.round(durationMs / 1000)}
        aria-valuenow={Math.round(positionMs / 1000)}
        aria-valuetext={`${formatTime(positionMs)} of ${formatTime(durationMs)}`}
        onClick={seekByClick}
        onKeyDown={seekByKey}
      >
        {turns.map((turn) => (
          <span
            key={turn.id}
            className={`timeline-turn timeline-${turn.role}`}
            style={{ left: share(turn.start_ms), width: share(Math.max(turn.end_ms - turn.start_ms, 0)) }}
          />
        ))}
        <span className="timeline-head" style={{ left: share(positionMs) }} />
      </div>
      {failed && (
        <p role="alert" className="error">
          The recording could not be played.
        </p>
      )}
    </section>
  )
}
