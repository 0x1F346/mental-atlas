import { scaleTime } from 'd3-scale'

import { MARGIN, useWidth } from './TimeChart'

export type StripLane = {
  key: string
  name: string
  color: string
  marks: { at: Date; title: string; hollow?: boolean }[]
}

type Props = {
  lanes: StripLane[]
  from: Date
  to: Date
}

const ROW = 26
const LABEL_WIDTH = 0

/**
 * Dated things on the same time axis as the charts above them (plan v2 section 9.11):
 * one row for each sort of thing, one mark for each. It is a picture only; the list
 * under it says the same in words, so it is hidden from a screen reader.
 */
export default function EventStrip({ lanes, from, to }: Props) {
  const [ref, width] = useWidth()
  const x = scaleTime()
    .domain([from, to])
    .range([MARGIN.left + LABEL_WIDTH, width - MARGIN.right])
  const height = lanes.length * ROW + 8
  return (
    <div className="chart event-strip" ref={ref} aria-hidden="true">
      <svg width={width} height={height}>
        {lanes.map((lane, index) => {
          const y = index * ROW + ROW / 2 + 4
          return (
            <g key={lane.key} data-lane={lane.key}>
              <line className="chart-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y} y2={y} />
              <text className="chart-tick strip-lane" x={MARGIN.left} y={y - 7}>
                {lane.name}
              </text>
              {lane.marks
                .filter((mark) => mark.at >= from && mark.at <= to)
                .map((mark, at) => (
                  <circle
                    key={at}
                    className="chart-mark"
                    cx={x(mark.at)}
                    cy={y}
                    r={4.5}
                    fill={mark.hollow ? 'var(--ground)' : lane.color}
                    stroke={mark.hollow ? lane.color : undefined}
                  >
                    <title>{mark.title}</title>
                  </circle>
                ))}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
