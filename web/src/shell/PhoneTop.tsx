import { Link } from 'react-router-dom'

import { Icon } from '../icons'
import RecordingLight from '../recording/RecordingLight'
import { FROM_TOP } from './trail'

/**
 * The top of a phone's screen (D-182): what is being recorded, and the Bad Day Plan, which is
 * one press away on every screen. Over a page it is a sign alone, and leaves the page its title.
 */
export default function PhoneTop({ onAtlas }: { onAtlas: boolean }) {
  return (
    <header className={`phone-top no-print${onAtlas ? '' : ' slim'}`}>
      {onAtlas && <span className="phone-name">Mental Atlas</span>}
      <div className="phone-top-end">
        <RecordingLight />
        <Link to="/plan" state={FROM_TOP} className="phone-plan" aria-label="Bad Day Plan">
          <Icon name="plan" size={19} />
          {onAtlas && <span>Bad Day Plan</span>}
        </Link>
      </div>
    </header>
  )
}
