import { scaleLinear, scaleTime } from 'd3-scale'
import { line } from 'd3-shape'
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

/** One measure over time. `color` is a CSS colour, normally a design token. */
export type Series = {
  key: string
  name: string
  color: string
  // A second way to tell the series apart where two marks sit on each other.
  marker: 'circle' | 'square'
  points: { at: Date; value: number }[]
}

type Props = {
  // What the chart shows, for a screen reader. The values themselves are in the table view.
  label: string
  series: Series[]
  from: Date
  to: Date
  // The value axis: both ends and every tick, lowest first.
  ticks: number[]
  // Words for a value, for the tooltip.
  describe?: (seriesKey: string, value: number) => string
  height?: number
  // Dated things drawn as vertical lines behind the series, such as a change of dose.
  // The chart places them and says nothing about what came after.
  markers?: ChartMarker[]
}

export type ChartMarker = { at: Date; label: string }

export const MARGIN = { top: 12, right: 16, bottom: 28, left: 28 }
const FALLBACK_WIDTH = 640
const DAY = 86_400_000
const dayFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const momentFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})

/** Follow the width the chart is given, so text keeps its size on a phone. */
export function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(FALLBACK_WIDTH)
  useEffect(() => {
    const element = ref.current
    if (!element || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width > 0) setWidth(Math.round(entry.contentRect.width))
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

/**
 * A line chart of one or more series over time, on one value axis (plan v2 section 10:
 * every chart in the app is drawn here, with d3-scale and d3-shape). Points are joined in
 * order; a stretch with no points is not marked in any way. The pointer or the arrow keys
 * pick a moment, and one readout gives every series at it.
 */
export default function TimeChart({ label, series, from, to, ticks, describe, height = 220, markers = [] }: Props) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)

  // Every moment that has a point, in order: what the crosshair snaps to.
  const moments = useMemo(
    () =>
      [...new Set(series.flatMap((one) => one.points.map((point) => point.at.getTime())))]
        .filter((time) => time >= from.getTime() && time <= to.getTime())
        .sort((a, b) => a - b),
    [series, from, to],
  )
  const x = scaleTime()
    .domain([from, to])
    .range([MARGIN.left, width - MARGIN.right])
  const y = scaleLinear()
    .domain([ticks[0] ?? 0, ticks[ticks.length - 1] ?? 1])
    .range([height - MARGIN.bottom, MARGIN.top])
  const days = Math.max(1, Math.round((to.getTime() - from.getTime()) / DAY))
  const dateTicks = x.ticks(Math.max(2, Math.min(days, Math.floor(width / 90))))
  const path = line<{ at: Date; value: number }>()
    .x((point) => x(point.at))
    .y((point) => y(point.value))

  function nearest(clientX: number, target: SVGSVGElement) {
    if (moments.length === 0) return null
    const at = x.invert(clientX - target.getBoundingClientRect().left).getTime()
    let best = 0
    let gap = Infinity
    moments.forEach((time, index) => {
      if (Math.abs(time - at) < gap) {
        best = index
        gap = Math.abs(time - at)
      }
    })
    return best
  }

  function onMove(event: PointerEvent<SVGSVGElement>) {
    setActive(nearest(event.clientX, event.currentTarget))
  }

  function onKey(event: KeyboardEvent<SVGSVGElement>) {
    if (moments.length === 0) return
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault()
      const step = event.key === 'ArrowRight' ? 1 : -1
      setActive((before) =>
        before === null ? (step > 0 ? 0 : moments.length - 1) : Math.max(0, Math.min(moments.length - 1, before + step)),
      )
    } else if (event.key === 'Escape') {
      setActive(null)
    }
  }

  const moment = active === null ? null : (moments[active] ?? null)
  const readout =
    moment === null
      ? []
      : series.flatMap((one) => {
          const point = one.points.find((candidate) => candidate.at.getTime() === moment)
          return point ? [{ one, value: point.value }] : []
        })
  const crossX = moment === null ? 0 : x(new Date(moment))
  const marked = markers.filter((marker) => marker.at >= from && marker.at <= to)
  return (
    <div className="chart" ref={ref}>
      {series.length > 1 && (
        <ul className="chart-legend" aria-label="Series">
          {series.map((one) => (
            <li key={one.key}>
              <svg width="22" height="12" aria-hidden="true">
                <line x1="0" y1="6" x2="22" y2="6" stroke={one.color} strokeWidth="2" strokeLinecap="round" />
                <Marker shape={one.marker} cx={11} cy={6} color={one.color} />
              </svg>
              {one.name}
            </li>
          ))}
        </ul>
      )}
      {/* The readout has its own row, so it never covers the lines and nothing jumps. */}
      <p className="chart-readout" role={moment === null ? undefined : 'status'}>
        {moment !== null && (
          <>
            <span className="chart-readout-when">{momentFormat.format(new Date(moment))}</span>
            {readout.map(({ one, value }) => (
              <span key={one.key} className="chart-readout-row">
                <svg width="14" height="8" aria-hidden="true">
                  <line x1="0" y1="4" x2="14" y2="4" stroke={one.color} strokeWidth="2" strokeLinecap="round" />
                </svg>
                <strong>{describe ? describe(one.key, value) : value}</strong>
                <span>{one.name}</span>
              </span>
            ))}
          </>
        )}
      </p>
      <div className="chart-plot">
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={label}
          tabIndex={0}
          onPointerMove={onMove}
          onPointerDown={onMove}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={onKey}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="chart-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              <text className="chart-tick" x={MARGIN.left - 8} y={y(tick)} dy="0.32em" textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          {dateTicks.map((tick) => (
            <text key={tick.getTime()} className="chart-tick" x={x(tick)} y={height - 8} textAnchor="middle">
              {dayFormat.format(tick)}
            </text>
          ))}
          {marked.map((marker, index) => (
            <line
              key={`${marker.at.getTime()}-${index}`}
              className="chart-marker"
              x1={x(marker.at)}
              x2={x(marker.at)}
              y1={MARGIN.top}
              y2={height - MARGIN.bottom}
            >
              <title>{marker.label}</title>
            </line>
          ))}
          {moment !== null && (
            <line className="chart-cross" x1={crossX} x2={crossX} y1={MARGIN.top} y2={height - MARGIN.bottom} />
          )}
          {series.map((one) => {
            const shown = one.points.filter((point) => point.at >= from && point.at <= to)
            return (
              <g key={one.key} data-series={one.key}>
                <path className="chart-line" d={path(shown) ?? undefined} stroke={one.color} />
                {shown.map((point) => (
                  <Marker
                    key={point.at.getTime()}
                    shape={one.marker}
                    cx={x(point.at)}
                    cy={y(point.value)}
                    color={one.color}
                    lifted={point.at.getTime() === moment}
                  />
                ))}
              </g>
            )
          })}
        </svg>
      </div>
      {marked.length > 0 && (
        <ul className="chart-markers" aria-label="Marked on the chart">
          {marked.map((marker, index) => (
            <li key={`${marker.at.getTime()}-${index}`}>
              <svg width="10" height="12" aria-hidden="true">
                <line className="chart-marker" x1="5" x2="5" y1="0" y2="12" />
              </svg>
              <span className="chart-marker-when">{dayFormat.format(marker.at)}</span> {marker.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Marker(props: { shape: Series['marker']; cx: number; cy: number; color: string; lifted?: boolean }) {
  // A ring in the surface colour keeps a mark apart from the line and from its neighbour.
  const size = props.lifted ? 5.5 : 4
  return props.shape === 'circle' ? (
    <circle className="chart-mark" cx={props.cx} cy={props.cy} r={size} fill={props.color} />
  ) : (
    <rect
      className="chart-mark"
      x={props.cx - size - 1}
      y={props.cy - size - 1}
      width={(size + 1) * 2}
      height={(size + 1) * 2}
      rx="1.5"
      fill={props.color}
    />
  )
}
