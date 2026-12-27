import BringToTherapy from '../therapy/BringToTherapy'
import type { Subject } from './ask'
import AskLjos from './AskLjos'

/**
 * What can be done with anything in the atlas, side by side (D-173): ask Ljós about it,
 * on the left, and flag it for therapy, on the right.
 */
export default function TakeWith({ ask = true, called, ...subject }: Subject & { ask?: boolean; called?: string }) {
  return (
    <div className="take-with">
      {ask && <AskLjos {...subject} />}
      <BringToTherapy kind={subject.kind as Parameters<typeof BringToTherapy>[0]['kind']} id={subject.id} name={called ?? subject.name} />
    </div>
  )
}
