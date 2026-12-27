import { useCallback, useLayoutEffect, useMemo, useState, useSyncExternalStore } from 'react'

import { LIFE_AREA_LABELS } from '../api/generated/vocabulary'
import { TYPE_LABELS } from './appearance'
import type { Scene } from './scene'
import type { Landmark, Link } from './types'
import { WORDS, type MapView } from './view'

/** What the sky says of the thing that is pointed at. */
interface Telling {
  /** What it is about, by the key of its button. */
  key: string
  kind: string
  name: string
  guess: boolean
  about: string | null
}

const NEIGHBOURS = 3
const LIST = new Intl.ListFormat('en', { type: 'conjunction' })

/** What a rune is most tied to, for one that has no description of its own. */
function company(scene: Scene, links: readonly Link[], id: string): string | null {
  const names = links
    .filter((link) => link.from_id === id || link.to_id === id)
    .sort((a, b) => b.evidence_count - a.evidence_count)
    .flatMap((link) => scene.byId.get(link.from_id === id ? link.to_id : link.from_id) ?? [])
    .filter((rune) => !rune.mark.is_self)
    .map((rune) => rune.mark.name)
  const nearest = [...new Set(names)].slice(0, NEIGHBOURS)
  return nearest.length > 0 ? `Connected to ${LIST.format(nearest)}` : null
}

/** The words for one key, or null for what says its own name, such as a part of life. */
export function tellingOf(
  scene: Scene,
  links: readonly Link[],
  key: string,
  /** Every rune, for one that is pointed at in a list while the sky does not show it. */
  marks: readonly Landmark[] = [],
): Telling | null {
  const [type, id] = key.split(/:(.*)/s)
  if (!id) return null
  if (type === 'rune' || type === 'echo') {
    const echo = type === 'echo' ? scene.echoes.find((one) => one.id === id) : undefined
    const mark = echo?.of ?? scene.byId.get(id)?.mark ?? marks.find((one) => one.id === id)
    if (!mark) return null
    const about = mark.about ?? (mark.is_self ? null : company(scene, links, mark.id))
    return {
      key,
      kind: TYPE_LABELS[mark.type],
      name: mark.name,
      guess: mark.is_hypothesis,
      about: echo ? [`Also in ${LIFE_AREA_LABELS[echo.area]}`, about].filter(Boolean).join('. ') : about,
    }
  }
  if (type === 'route') {
    const route = scene.routes.find((one) => one.route.id === id)
    if (!route) return null
    // Its name already says what follows what.
    const { name, event_count: seen, is_hypothesis: guess } = route.route
    const about = seen > 1 ? `Seems to repeat: seen in ${seen} events` : 'Seems to repeat'
    return { key, kind: TYPE_LABELS.pattern, name, guess, about }
  }
  if (type === 'marker') {
    const marker = scene.markers.find((one) => one.marker.id === id)
    if (!marker) return null
    const { kind, name, is_hypothesis: guess } = marker.marker
    const about =
      kind === 'tension'
        ? 'These seem to pull against each other'
        : `About ${LIST.format(marker.runes.map((rune) => rune.mark.name))}`
    return { key, kind: TYPE_LABELS[kind], name, guess, about }
  }
  return null
}

interface Props {
  view: MapView
  scene: Scene
  links: readonly Link[]
  marks: readonly Landmark[]
  /** Whose card is open. The card says all of this and more. */
  open: string | null
}

/**
 * One box of words for the whole sky (D-157): what kind of thing is pointed at, its name
 * and a line about it. The buttons say the same to a reader, so this is for the eye only.
 */
export default function SkyWords({ view, scene, links, marks, open }: Props) {
  const watch = useCallback((changed: () => void) => view.watch(changed), [view])
  const pointed = useSyncExternalStore(watch, () => view.hovered)
  const now = useMemo(() => {
    if (!pointed || (open && pointed.endsWith(`:${open}`))) return null
    return tellingOf(scene, links, pointed, marks)
  }, [scene, links, marks, pointed, open])
  // It keeps its last words while it fades away.
  const [told, setTold] = useState(now)
  if (now && now !== told) setTold(now)
  const shown = now ?? told

  useLayoutEffect(() => {
    if (shown) view.tell(shown.key)
  }, [view, shown])

  return (
    <div className={`sky-words${now ? ' shown' : ''}`} data-at={WORDS} aria-hidden="true">
      {shown && (
        <>
          <p className="sky-words-name">
            <span className="sky-words-kind">{shown.kind}:</span> {shown.name}{' '}
            {shown.guess && <span className="strand-tag">Hypothesis</span>}
          </p>
          {shown.about && <p className="sky-words-about">{shown.about}</p>}
        </>
      )}
    </div>
  )
}
