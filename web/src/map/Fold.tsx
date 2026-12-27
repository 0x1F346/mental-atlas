import { type ReactNode, useId, useState } from 'react'

import { Icon } from '../icons'

const KEY = 'atlas.folded.'

function wasFolded(name: string): boolean {
  try {
    return localStorage.getItem(KEY + name) === '1'
  } catch {
    return false
  }
}

function keep(name: string, folded: boolean) {
  try {
    if (folded) localStorage.setItem(KEY + name, '1')
    else localStorage.removeItem(KEY + name)
  } catch {
    // A browser that keeps nothing opens it each time.
  }
}

interface Props {
  title: string
  /** What it is remembered by, so that one folded away stays folded on the next card. */
  name: string
  count?: number
  children: ReactNode
}

/** A part of a card that folds away under its title. */
export default function Fold({ title, name, count, children }: Props) {
  const id = useId()
  const [folded, setFolded] = useState(() => wasFolded(name))
  return (
    <section aria-label={title} className="panel-section fold">
      <h3>
        <button
          type="button"
          className="fold-toggle"
          aria-expanded={!folded}
          aria-controls={id}
          onClick={() => {
            setFolded(!folded)
            keep(name, !folded)
          }}
        >
          {title}
          {count !== undefined && <span className="fold-count">{count}</span>}
          <Icon name="chevron" size={18} />
        </button>
      </h3>
      <div id={id} className="fold-body" hidden={folded}>
        {children}
      </div>
    </section>
  )
}
