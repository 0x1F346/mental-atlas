import { Icon } from '../icons'
import { type Subject, useAsk } from './ask'

/** "Ask Ljós about this", on the card of anything he can be asked about. */
export default function AskLjos({ kind, id, name }: Subject) {
  const ask = useAsk()
  if (!ask) return null
  return (
    <button type="button" className="quiet small ask-ljos" onClick={() => ask({ kind, id, name })}>
      <Icon name="talk" size={15} /> Ask Ljós about this
    </button>
  )
}
