import { memo, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties, MouseEvent, ReactNode, RefObject } from 'react'

import { LIFE_AREA_LABELS, type LifeArea } from '../api/generated/vocabulary'
import { areaCss } from '../cosmos/areas'
import { useSky } from '../cosmos/context'
import { Icon } from '../icons'
import { derivedLabel, landmarkLabel, STATUS_LABELS } from './appearance'
import type { SkyRune } from './layout'
import { phrasesOf } from './relationships'
import SkyWords from './SkyWords'
import { buildScene, glyphRadius, type Thread } from './scene'
import type { MapRendererProps, Place } from './types'
import { FALLBACK_SIZE, MapView, NO_CLEAR, PHONE } from './view'

const ZOOM_STEP = 1.5

function useFrameSize(ref: RefObject<HTMLDivElement | null>) {
  const [size, setSize] = useState(FALLBACK_SIZE)
  useLayoutEffect(() => {
    const element = ref.current
    if (!element) return
    const measure = () => {
      const width = element.clientWidth
      const height = element.clientHeight
      if (width > 0 && height > 0) {
        setSize((before) => (before.width === width && before.height === height ? before : { width, height }))
      }
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [ref])
  return size
}

/** What a reader hears for a relationship line. */
export function relationshipName(thread: Pick<Thread, 'from' | 'to' | 'line'>): string {
  const verb = thread.line.type.replaceAll('_', ' ').toLowerCase()
  return `Relationship: ${thread.from.mark.name} ${verb} ${thread.to.mark.name}${thread.line.isHypothesis ? ' (hypothesis)' : ''}`
}

/** What is written on the line. It is read the way the line's arrow points. */
function phraseOf(thread: Thread): string {
  return phrasesOf(thread.line.type)[0].toLowerCase()
}

interface RuneProps {
  rune: SkyRune
  phone: boolean
  selected: boolean
  dimmed: boolean
  faint: boolean
  /** Whether Tab stops here: only what is close enough to be seen. */
  reachable: boolean
  onSelect: (id: string, compare?: boolean) => void
}

/** The button over one rune. The canvas draws it; this is what is pressed, focused and read out. */
const RuneButton = memo(function RuneButton({ rune, phone, selected, dimmed, faint, reachable, onSelect }: RuneProps) {
  const { mark } = rune
  const label = `${landmarkLabel(mark)}${faint ? ', no time given' : ''}`
  const names = ['lm', `status-${mark.status}`]
  if (selected) names.push('selected')
  if (mark.is_self) names.push('self')
  if (dimmed) names.push('dimmed')
  if (faint) names.push('faint')
  return (
    <button
      type="button"
      className={names.join(' ')}
      style={{ '--size': `${Math.max(38, Math.round(glyphRadius(rune, phone) * 3.2))}px` } as CSSProperties}
      aria-label={label}
      aria-pressed={selected}
      tabIndex={reachable ? 0 : -1}
      data-at={`rune:${mark.id}`}
      data-x={mark.x}
      data-y={mark.y}
      data-area={mark.life_area}
      onClick={(event) => (event.shiftKey ? onSelect(mark.id, true) : onSelect(mark.id))}
    />
  )
})

/**
 * The atlas as a universe (D-120): the six life areas are regions of one sky, what belongs
 * together is a constellation, and every concept is a star that becomes a carved rune up
 * close. The canvas behind the app draws it; this holds the real buttons over it, so all
 * of it can be reached by keyboard and read out, and it works where nothing can be drawn.
 */
export default function CosmosMapRenderer(props: MapRendererProps) {
  const {
    selectedNodeId,
    selectedEdgeId,
    compareNodeId = null,
    selectedDerivedId = null,
    destination = null,
    returnTo = null,
    onLeave,
    handle,
    faintIds,
    clear = NO_CLEAR,
    era = 0,
    controls,
    welcome,
    onSelectNode,
    onSelectEdge,
    onSelectDerived,
    onArrive,
    onOpenAway,
  } = props
  const sky = useSky()
  const frameRef = useRef<HTMLDivElement>(null)
  const frame = useFrameSize(frameRef)
  const phone = frame.width <= PHONE
  const tall = frame.height > frame.width * 1.1
  const scene = useMemo(() => buildScene(props, tall), [props, tall])

  // Where the view is, as far as the buttons need to know it.
  const [where, setWhere] = useState<{ place: Place; depth: number }>({ place: { level: 'universe' }, depth: 0 })
  const [view] = useState(() => new MapView((place, depth) => setWhere({ place, depth })))
  const { place, depth } = where
  useEffect(() => {
    onArrive?.(place)
    // Only a new place is news; the caller's function may be new each time.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [place])

  useEffect(() => (sky ? sky.attach(view) : undefined), [sky, view])
  useEffect(() => (frameRef.current ? view.listen(frameRef.current) : undefined), [view])

  /** With no sky to draw on there is no clock either, so the buttons are put in place at once. */
  const settle = useCallback(() => {
    if (!sky?.drawing) view.settle()
  }, [sky, view])
  useLayoutEffect(() => {
    view.show(scene, era)
    view.resize(frame.width, frame.height, clear)
    if (frameRef.current) view.collect(frameRef.current)
    view.measure()
    settle()
  })

  // Going where the page says, and to whatever has been chosen.
  useEffect(() => {
    if (destination) view.go(destination)
    settle()
  }, [destination, view, settle])
  useEffect(() => {
    if (returnTo) view.goBack(returnTo, returnTo.place)
    settle()
  }, [returnTo, view, settle])
  useImperativeHandle(
    handle,
    () => ({
      where: () => (view.camera.s > 0 ? { ...view.camera, place: view.place } : null),
      up: () => {
        const moved = view.up()
        if (moved && !sky?.drawing) view.settle()
        return moved
      },
      point: (id) => view.point(id === null ? null : `rune:${id}`),
    }),
    [view, sky],
  )
  const chosen = scene.selected?.id ?? null
  const between = compareNodeId !== null && props.highlightIds ? [...props.highlightIds].sort().join() : null
  const open = selectedDerivedId
  useEffect(() => {
    const now = view.scene
    if (!now) return
    const derived = open
      ? (now.routes.find((one) => one.route.id === open)?.steps ?? now.markers.find((one) => one.marker.id === open)?.runes)
      : null
    if (derived) view.fit(derived)
    else if (between) view.fit(between.split(',').flatMap((id) => now.byId.get(id) ?? []))
    else if (chosen) {
      const rune = now.byId.get(chosen)
      if (rune) view.goToRune(rune)
    }
    settle()
    // Not when a panel moves: the view keeps what was chosen where the panels leave room.
  }, [chosen, between, open, view, settle])

  const select = useCallback(
    (id: string, compare?: boolean) => (compare ? onSelectNode(id, true) : onSelectNode(id)),
    [onSelectNode],
  )

  /** A press that moved the sky is not a click on what it began on. */
  function onClickCapture(event: MouseEvent<HTMLDivElement>) {
    // A press of a key moves nothing, whatever was dragged before it.
    if (!view.endedDrag() || event.detail === 0) return
    event.stopPropagation()
    event.preventDefault()
  }

  function enter(area: LifeArea) {
    onLeave?.()
    if (selectedNodeId || selectedDerivedId) onSelectNode(null)
    view.go({ level: 'area', area })
    settle()
  }

  function onBackground(event: MouseEvent<HTMLDivElement>) {
    const pressed = (event.target as Element).closest<HTMLElement>('button, a, [data-still]')
    if (!pressed) {
      // No part of the sky is nobody's: a press on it goes to the part of life it lies nearest (D-175).
      const box = event.currentTarget.getBoundingClientRect()
      const area = view.areaAt(event.clientX - box.left, event.clientY - box.top)
      if (area) enter(area)
      else onSelectNode(null)
    }
    // Pressed with a pointer, the thing does not keep the keyboard. Otherwise the next key,
    // such as Escape, leaves a focus ring around a part of life that is no longer open.
    else if (event.detail > 0 && pressed.matches('button[data-at]')) pressed.blur()
  }

  // What the keyboard is on is pointed at like anything under a pointer.
  const focused = useRef<string | null>(null)
  /** Tab can reach a rune the view has moved away from: bring it back. */
  function onFocus(event: { target: EventTarget }) {
    const target = event.target as HTMLElement
    const [kind, id] = (target.dataset.at ?? '').split(/:(.*)/s)
    const rune = kind === 'rune' && id ? scene.byId.get(id) : undefined
    if (!matchesFocus(target)) return
    if (target.dataset.at) {
      focused.current = target.dataset.at
      view.point(target.dataset.at)
    }
    if (!rune) return
    if (depth < 2 || !view.inSight(view.sx(rune.x), view.sy(rune.y), 10)) view.goToRune(rune)
  }

  function onBlur() {
    if (focused.current && focused.current === view.hovered) view.point(null)
    focused.current = null
  }

  const reachable = (rune: SkyRune) =>
    rune.id === selectedNodeId ||
    (depth === 2 && place.level === 'constellation'
      ? rune.constellation === place.id
      : place.level === 'area' && rune.area === place.area && (depth === 2 || rune.constellation === null))

  return (
    <div
      ref={frameRef}
      className="map-frame cosmos"
      role="group"
      aria-label="Your universe"
      data-depth={depth}
      onClickCapture={onClickCapture}
      onClick={onBackground}
      onFocus={onFocus}
      onBlur={onBlur}
    >
      {scene.sky.areas.map((area) => {
        const light = scene.light.get(area.key) ?? area.light
        return (
          <button
            key={area.key}
            type="button"
            className="region"
            data-at={`area:${area.key}`}
            data-area={area.key}
            data-light={light > 0 ? 'lit' : 'dark'}
            data-here={place.level !== 'universe' && place.area === area.key ? '' : undefined}
            style={{ '--c': areaCss(area.key), '--light': light } as CSSProperties}
            aria-label={`${area.name}${light > 0 ? '' : props.light ? ', nothing from this time yet' : ', nothing known yet'}`}
            onClick={() => enter(area.key)}
          />
        )
      })}
      {scene.constellations.map((one) => (
        <button
          key={one.id}
          type="button"
          className={`constellation${one.guess ? ' status-hypothesis' : ''}`}
          data-at={`constellation:${one.id}`}
          data-theme={one.theme && one.label === one.theme.name ? one.theme.id : undefined}
          data-here={place.level === 'constellation' && place.id === one.id ? '' : undefined}
          style={{ '--c': areaCss(one.area) } as CSSProperties}
          tabIndex={place.level !== 'universe' && place.area === one.area ? 0 : -1}
          aria-label={`Constellation: ${one.label}${one.guess && one.theme ? ` (${STATUS_LABELS[one.theme.status].toLowerCase()})` : ''}, ${one.shown.length} runes`}
          onClick={() => {
            onLeave?.()
            if (selectedNodeId || selectedDerivedId) onSelectNode(null)
            view.go({ level: 'constellation', area: one.area, id: one.id })
            settle()
          }}
        />
      ))}
      {scene.routes.map(({ route }) => (
        <DerivedButton
          key={route.id}
          at={`route:${route.id}`}
          className={`route status-${route.status}`}
          label={derivedLabel('Pattern', route)}
          chosen={route.id === selectedDerivedId}
          data={{ 'data-route': route.id }}
          onChoose={() => onSelectDerived?.('pattern', route.id)}
        >
          <Icon name="pattern" size={15} />
        </DerivedButton>
      ))}
      {scene.threads.map((thread) => {
        const { line } = thread
        const active = line.edgeId === selectedEdgeId
        const names = ['strand']
        if (thread.clash) names.push('tension')
        if (thread.guess) names.push('hypothesis')
        if (active) names.push('active')
        return (
          <button
            key={line.edgeId}
            type="button"
            className={names.join(' ')}
            data-at={`thread:${line.edgeId}`}
            aria-label={relationshipName(thread)}
            aria-pressed={active}
            onClick={() => onSelectEdge(line.edgeId)}
          >
            <span className="strand-words">{phraseOf(thread)}</span>
            {thread.guess && <span className="strand-tag">Hypothesis</span>}
          </button>
        )
      })}
      {scene.echoes.map((echo) => {
        const on = echo.of.id === selectedNodeId || echo.of.id === compareNodeId
        const label = `${landmarkLabel(echo.of)}, also in ${LIFE_AREA_LABELS[echo.area]}`
        return (
          <button
            key={echo.id}
            type="button"
            className={`lm echo status-${echo.of.status}${on ? ' selected' : ''}`}
            aria-label={label}
            aria-pressed={on}
            tabIndex={place.level === 'area' && place.area === echo.area ? 0 : -1}
            data-at={`echo:${echo.id}`}
            data-echo-of={echo.of.id}
            data-area={echo.area}
            onClick={(event) => select(echo.of.id, event.shiftKey)}
          />
        )
      })}
      {scene.runes.map((rune) => {
        const on = rune.id === selectedNodeId || rune.id === compareNodeId
        return (
          <RuneButton
            key={rune.id}
            rune={rune}
            phone={phone}
            selected={on}
            dimmed={scene.lit !== null && !scene.lit.has(rune.id) && !on}
            faint={faintIds?.has(rune.id) ?? false}
            reachable={reachable(rune)}
            onSelect={select}
          />
        )
      })}
      {scene.markers.map(({ marker, runes }) => (
        <DerivedButton
          key={marker.id}
          at={`marker:${marker.id}`}
          className={`marker marker-${marker.kind} status-${marker.status}${runes.length === 1 ? ' beside' : ''}`}
          label={derivedLabel(marker.kind === 'tension' ? 'Tension' : 'Blind spot', marker)}
          chosen={marker.id === selectedDerivedId}
          data={{ 'data-marker': marker.id }}
          onChoose={() => onSelectDerived?.(marker.kind, marker.id)}
        >
          <Icon name={marker.kind} size={13} />
        </DerivedButton>
      ))}
      {scene.compared === null &&
        scene.threads.map((thread) => {
          const { other, away, line } = thread
          const area = LIFE_AREA_LABELS[other.area]
          return (
            <button
              key={line.edgeId}
              type="button"
              className={`sign${away ? ' elsewhen' : ''}`}
              data-at={`sign:${line.edgeId}`}
              style={{ '--c': areaCss(other.area) } as CSSProperties}
              aria-label={`Go to ${other.mark.name}, in ${away ?? area}`}
              tabIndex={-1}
              onClick={() => (away ? onOpenAway?.(other.id) : select(other.id))}
            >
              <span className="sign-point" aria-hidden="true" />
              {other.mark.name}
              <span className="sign-where">{away ?? area}</span>
              {thread.guess && <span className="strand-tag">Hypothesis</span>}
            </button>
          )
        })}

      <SkyWords
        view={view}
        scene={scene}
        links={props.document.links}
        marks={props.document.landmarks}
        open={selectedDerivedId ?? selectedNodeId}
      />

      {welcome && (
        <div className="welcome" data-at="welcome">
          {welcome}
        </div>
      )}

      <div className="map-corner" data-still>
        {controls}
        <div className="map-controls glass" role="group" aria-label="Zoom">
          <button type="button" className="icon-button" aria-label="Zoom in" onClick={() => zoom(ZOOM_STEP)}>
            <Icon name="plus" size={18} />
          </button>
          <button type="button" className="icon-button" aria-label="Zoom out" onClick={() => zoom(1 / ZOOM_STEP)}>
            <Icon name="minus" size={18} />
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="See the whole universe"
            onClick={() => {
              onLeave?.()
              view.go({ level: 'universe' })
              settle()
            }}
          >
            <Icon name="fit" size={18} />
          </button>
        </div>
      </div>
    </div>
  )

  function zoom(factor: number) {
    view.zoomBy(factor)
    settle()
  }
}

/** Focus that came from the keyboard. Where the browser cannot say, it is taken as such. */
function matchesFocus(element: HTMLElement): boolean {
  try {
    return element.matches(':focus-visible')
  } catch {
    return true
  }
}

interface DerivedProps {
  at: string
  className: string
  label: string
  chosen: boolean
  data: Record<`data-${string}`, string>
  onChoose: () => void
  children: ReactNode
}

/** A pattern, a tension or a blind spot: a small sign. `SkyWords` says its name. */
function DerivedButton({ at, className, label, chosen, data, onChoose, children }: DerivedProps) {
  return (
    <button
      type="button"
      className={`${className} derived-sign${chosen ? ' selected' : ''}`}
      aria-label={label}
      aria-pressed={chosen}
      data-at={at}
      {...data}
      onClick={onChoose}
    >
      {children}
    </button>
  )
}
