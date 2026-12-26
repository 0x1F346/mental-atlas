import { useEffect, useRef } from 'react'

import type { Home } from '../api/client'
import type { Subject } from './ask'
import Ljos from './Ljos'
import { Talk } from './TalkPage'

interface Props {
  /** How he is and how much he knows. Without it he is simply there, listening. */
  home: Home | null
  open: boolean
  onOpen: (open: boolean) => void
  /** What the owner asked about from its card in the atlas, if anything. */
  subject?: Subject | null
  onSubjectOff?: () => void
}

/**
 * Ljós in the corner of every page (D-131). A small bubble beside him says he can be
 * talked to. Pressing him opens the conversation in a window of its own, over the page,
 * with a solid ground behind the words so the sky does not get in their way.
 */
export default function LjosDock({ home, open, onOpen, subject = null, onSubjectOff }: Props) {
  const pane = useRef<HTMLDivElement>(null)

  // Escape puts the window away while the keyboard is in it.
  useEffect(() => {
    if (!open) return
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || !pane.current?.contains(document.activeElement)) return
      event.stopPropagation()
      onOpen(false)
    }
    document.addEventListener('keydown', onKey, true)
    return () => document.removeEventListener('keydown', onKey, true)
  }, [open, onOpen])

  const met = home?.ljos?.met ?? true
  if (open) {
    return (
      <div ref={pane} className="ljos-window no-print" role="dialog" aria-label="Conversation with Ljós">
        <Talk embedded onClose={() => onOpen(false)} subject={subject} onSubjectOff={onSubjectOff} />
      </div>
    )
  }
  return (
    <button
      type="button"
      className="ljos-dock no-print"
      aria-label={met ? 'Talk with Ljós' : 'Meet Ljós'}
      aria-expanded={false}
      aria-keyshortcuts="Alt+L"
      title={`${met ? 'Talk with Ljós' : 'Meet Ljós'} (Alt+L)`}
      onClick={() => onOpen(true)}
    >
      <span className="ljos-bubble" aria-hidden="true">
        {met ? '…' : 'Shall we meet?'}
      </span>
      <Ljos state={home?.ljos?.state ?? 'listening'} glow={home?.ljos?.glow ?? 0.3} size={104} decorative />
    </button>
  )
}
