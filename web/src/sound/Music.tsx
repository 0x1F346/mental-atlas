import { type ReactNode, useEffect, useState } from 'react'

import { Icon } from '../icons'
import { DroneContext, useDrone } from './context'
import { Drone } from './drone'

/**
 * Holds the music, so that it goes on from page to page. Once the owner is signed in it
 * plays unless they turned it off (D-125): the app says when, this only holds it.
 */
export function MusicProvider({ children }: { children: ReactNode }) {
  const [drone] = useState(() => (Drone.possible ? new Drone() : null))
  useEffect(() => {
    if (!drone) return
    // Under a recording that is played, on any page, the music goes on, lower (D-138).
    const ways = new Map<EventTarget, () => void>()
    const begin = (event: Event) => {
      if (event.target && !ways.has(event.target)) ways.set(event.target, drone.playUnder())
    }
    const end = (event: Event) => {
      if (!event.target) return
      ways.get(event.target)?.()
      ways.delete(event.target)
    }
    // Whatever was playing on a page that has been left says nothing more.
    const swept = window.setInterval(() => {
      for (const [target, back] of ways) {
        if (target instanceof HTMLMediaElement && target.isConnected && !target.paused) continue
        back()
        ways.delete(target)
      }
    }, 2_000)
    document.addEventListener('play', begin, true)
    document.addEventListener('pause', end, true)
    document.addEventListener('ended', end, true)
    return () => {
      window.clearInterval(swept)
      document.removeEventListener('play', begin, true)
      document.removeEventListener('pause', end, true)
      document.removeEventListener('ended', end, true)
      drone.stop()
    }
  }, [drone])
  return <DroneContext value={drone}>{children}</DroneContext>
}

/** Turns the music on and off. `whilePlaying` shows it only as a way to turn it off. */
export function MusicButton({ whilePlaying = false, className = '' }: { whilePlaying?: boolean; className?: string }) {
  const music = useDrone()
  if (!music || (whilePlaying && !music.playing)) return null
  return (
    <button
      type="button"
      className={`icon-button music-button ${className}`}
      aria-pressed={music.playing}
      aria-label="Quiet music"
      title={music.playing ? 'Turn the quiet music off' : 'Play quiet music'}
      onClick={music.toggle}
    >
      <Icon name={music.playing ? 'sound' : 'note'} size={18} />
    </button>
  )
}
