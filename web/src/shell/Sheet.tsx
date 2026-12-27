import { type ReactNode, useId, useRef } from 'react'

import { useModal, usePull } from './useSheet'

interface Props {
  title: string
  onClose: () => void
  children: ReactNode
}

/** A sheet from the foot of a phone's screen: pulled down, or pressed beside, it is put away (D-182). */
export default function Sheet({ title, onClose, children }: Props) {
  const sheet = useRef<HTMLElement>(null)
  const id = useId()
  useModal(sheet, onClose)
  usePull(sheet, true, { down: onClose, leaves: true })
  return (
    <div className="sheet-veil" onClick={(event) => event.target === event.currentTarget && onClose()}>
      <section ref={sheet} className="sheet" role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}>
        <button type="button" className="sheet-grip" aria-label="Close" onClick={onClose} />
        <h2 id={id}>{title}</h2>
        {children}
      </section>
    </div>
  )
}
