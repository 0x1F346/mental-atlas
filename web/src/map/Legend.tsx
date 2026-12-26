/** How to read the sky: what outlines, sizes, light and lines mean. */
export default function Legend() {
  return (
    <div className="legend" role="note" aria-label="Legend">
      <ul>
        <li>
          <span className="legend-orb status-stated" aria-hidden="true" />
          Stated: said in so many words
        </li>
        <li>
          <span className="legend-orb status-observed" aria-hidden="true" />
          Observed: seen, not said outright
        </li>
        <li>
          <span className="legend-orb status-hypothesis" aria-hidden="true" />
          Hypothesis: worked out, for you to judge
        </li>
        <li>
          <span className="legend-pair" aria-hidden="true">
            <span className="legend-dot small" />
            <span className="legend-dot" />
          </span>
          Larger when it has come up more often
        </li>
        <li>
          <span className="legend-pair" aria-hidden="true">
            <span className="legend-dot" />
            <span className="legend-dot faded" />
          </span>
          Dimmer when it has not come up for a while
        </li>
        <li>
          <span className="legend-pair" aria-hidden="true">
            <span className="legend-dot" />
            <span className="legend-dot past" />
          </span>
          Faint when it is past, or you have worked through it
        </li>
        <li>
          <span className="legend-light" aria-hidden="true" />
          A part of the universe glows with how much is known there
        </li>
        <li>
          <span className="legend-line clash" aria-hidden="true" />
          A line in this colour pulls apart or gets in the way
        </li>
        <li>
          <span className="legend-line" aria-hidden="true" />
          A dashed line is a hypothesis
        </li>
      </ul>
    </div>
  )
}
