import { Icon } from '../icons'
import { type Subject, useAsk } from './ask'

/** "Ask Ljós", on the card of anything he can be asked about. */
export default function AskLjos({ kind, id, name, sure = null }: Subject) {
  const ask = useAsk()
  if (!ask) return null
  return (
    <button
      type="button"
      className="quiet small ask-ljos"
      // A card holds one for the rune and one for each quote: said aloud, they are told apart.
      aria-label={kind === 'statement' ? 'Ask Ljós: this quote' : undefined}
      onClick={() => ask({ kind, id, name, sure })}
    >
      <Icon name="talk" size={15} /> Ask Ljós
    </button>
  )
}
