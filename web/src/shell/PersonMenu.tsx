import { useId, useRef } from 'react'
import { NavLink } from 'react-router-dom'

import { useAuth } from '../auth'
import { Icon } from '../icons'
import { FROM_TOP } from './trail'
import SignOut from '../recording/SignOut'
import { useMenu } from './NavMenu'

const PLACES = [
  { to: '/profile', label: 'Profile' },
  { to: '/settings', label: 'Settings' },
  { to: '/language', label: 'Language' },
  { to: '/how', label: 'About' },
]

/** The owner's own corner of the top bar: their rune, and everything about the app itself (D-164). */
export default function PersonMenu() {
  const root = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useMenu(root)
  const id = useId()
  const { me } = useAuth()
  return (
    <div className="person-menu" ref={root}>
      <button
        type="button"
        className="person-button"
        aria-label="You"
        title={me?.name ?? 'You'}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <Icon name="person" size={20} />
      </button>
      {open && (
        <ul id={id} className="nav-menu-list person-list glass">
          {PLACES.map((place) => (
            <li key={place.to}>
              <NavLink to={place.to} state={FROM_TOP} onClick={() => setOpen(false)}>
                {place.label}
              </NavLink>
            </li>
          ))}
          <li className="person-last">
            <SignOut />
          </li>
        </ul>
      )}
    </div>
  )
}
