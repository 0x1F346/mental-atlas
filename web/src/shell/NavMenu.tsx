import { useEffect, useId, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { Icon } from '../icons'

export interface MenuLink {
  to: string
  label: string
  /** A few words on what is there, shown under the name. */
  says?: string | null
}

interface Props {
  label: string
  links: MenuLink[]
  /** Shown beside the name: how many things are in it, when that is worth saying. */
  count?: number
}

/** One word in the top bar that opens a short list of places, each with what it is. */
export default function NavMenu({ label, links, count }: Props) {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const root = useRef<HTMLDivElement>(null)
  const id = useId()
  const here = links.some((link) => pathname === link.to || pathname.startsWith(`${link.to}/`))

  useEffect(() => {
    if (!open) return
    function onDown(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      setOpen(false)
      root.current?.querySelector('button')?.focus()
    }
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('pointerdown', onDown)
      document.removeEventListener('keydown', onKey, true)
    }
  }, [open])

  return (
    <div className="nav-menu" ref={root} role="group" aria-label={label}>
      <button
        type="button"
        className="nav-menu-button"
        aria-expanded={open}
        aria-controls={id}
        data-here={here || undefined}
        onClick={() => setOpen(!open)}
      >
        {label}
        {count !== undefined && <span className="nav-count">{count}</span>}
        <Icon name="chevron" size={14} />
      </button>
      {open && (
        <ul id={id} className="nav-menu-list glass">
          {links.map((link, index) => (
            <li key={`${link.to}:${index}`}>
              <NavLink to={link.to} onClick={() => setOpen(false)}>
                <span className="nav-menu-name">{link.label}</span>
                {link.says && <span className="nav-menu-says">{link.says}</span>}
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
