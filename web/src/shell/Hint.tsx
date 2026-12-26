import { type ReactNode, useId } from 'react'

interface Props {
  /** A sentence or two that says what the words under the pointer mean. */
  says: string
  children: ReactNode
  className?: string
}

/**
 * Words that explain themselves: resting the pointer on them, or reaching them by
 * keyboard, shows a short description beside them.
 */
export default function Hint({ says, children, className }: Props) {
  const id = useId()
  return (
    <span className={`hint${className ? ` ${className}` : ''}`} tabIndex={0} aria-describedby={id}>
      {children}
      <span role="tooltip" id={id} className="hint-tip">
        {says}
      </span>
    </span>
  )
}
