import { type ReactNode, useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'

import { Icon } from '../icons'
import { listOpen } from './escape'

interface Props {
  title: string
  /** Escape, or a press beside it: the answer that changes nothing. */
  onCancel: () => void
  children: ReactNode
  /** The answers to a question, as buttons. Without them it is a small form of its own, with a cross. */
  actions?: ReactNode
}

/**
 * A small question or form in the middle of the screen, which everything else waits for.
 * What is marked `data-first` has the keyboard first.
 */
export default function Dialog({ title, onCancel, children, actions }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const id = useId()
  // The keyboard goes back to where it was when the question is gone.
  useEffect(() => {
    const before = document.activeElement
    box.current?.querySelector<HTMLElement>('[data-first]')?.focus()
    return () => {
      if (before instanceof HTMLElement && before.isConnected) before.focus()
    }
  }, [])
  return createPortal(
    <div
      className="dialog-veil"
      onMouseDown={(event) => event.target === event.currentTarget && onCancel()}
      onKeyDown={(event) => {
        // An open list keeps its own Escape.
        if (event.key === 'Escape' && !listOpen()) {
          event.preventDefault()
          event.stopPropagation()
          onCancel()
        }
        if (event.key !== 'Tab') return
        // Tab stays inside it.
        const buttons = [...(box.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled)') ?? [])]
        const edge = event.shiftKey ? buttons[0] : buttons.at(-1)
        if (document.activeElement !== edge) return
        event.preventDefault()
        ;(event.shiftKey ? buttons.at(-1) : buttons[0])?.focus()
      }}
    >
      <div ref={box} className="dialog" role={actions ? 'alertdialog' : 'dialog'} aria-modal="true" aria-labelledby={`${id}-t`} aria-describedby={actions ? `${id}-d` : undefined}>
        <h2 id={`${id}-t`}>{title}</h2>
        {!actions && (
          <button type="button" className="icon-button dialog-close" aria-label="Close" title="Close (Esc)" onClick={onCancel}>
            <Icon name="close" size={20} />
          </button>
        )}
        <div id={`${id}-d`}>{children}</div>
        {actions && <div className="dialog-actions">{actions}</div>}
      </div>
    </div>,
    document.body,
  )
}
