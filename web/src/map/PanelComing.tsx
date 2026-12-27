import { Icon, typeIcon } from '../icons'
import { TYPE_LABELS } from './appearance'
import StandingMark from './StandingMark'
import type { Landmark } from './types'

/** The card of what has just been chosen, while its words are on their way. */
export default function PanelComing({ mark, onClose }: { mark: Landmark | undefined; onClose: () => void }) {
  return (
    <aside className="evidence-panel" aria-label="Evidence" aria-busy="true">
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind">
            {mark && <Icon name={typeIcon(mark.type)} size={15} />}
            {mark && TYPE_LABELS[mark.type]}
          </p>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
            <Icon name="close" size={20} />
          </button>
        </div>
        {mark && (
          <div className="panel-title">
            <StandingMark status={mark.status} line={mark.status_line} hypothesis={mark.is_hypothesis} />
            <h2>{mark.name}</h2>
          </div>
        )}
      </header>
    </aside>
  )
}
