import { Fragment } from 'react'

import { numberIn } from './number'

/**
 * How to reach someone, in the owner's own words. A number in it is a press away from a call
 * (D-182); everything else, and anything that might not be a number, stays as it was written.
 */
export default function Reach({ text, name }: { text: string; name: string }) {
  return text.split(/([,;\n])/).map((piece, index) => {
    const digits = numberIn(piece)
    return (
      <Fragment key={index}>
        {digits ? (
          <a href={`tel:${digits}`} className="plan-call" aria-label={`Call ${name}, ${piece.trim()}`}>
            {piece}
          </a>
        ) : (
          piece
        )}
      </Fragment>
    )
  })
}
