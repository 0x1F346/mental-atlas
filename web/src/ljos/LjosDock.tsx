import { useEffect, useRef } from 'react'

import type { Home } from '../api/client'
import { keepsEscape } from '../shell/escape'
import { usePhone } from '../shell/usePhone'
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
  const phone = usePhone()

  // He is over the atlas and over any page, so Escape puts him away before anything under
  // him is undone (D-158), wherever on the page the keyboard is. Another window, a menu
  // that is open or a box of words somewhere else keeps its own Escape.
  useEffect(() => {
    if (!open) return
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || !pane.current) return
      // A list or a search that is open in his window closes before the window does.
      if (pane.current.querySelector('.stance-button[aria-expanded="true"], .talk-search')) return
      const at = event.target instanceof Element ? event.target : null
      const menu = at?.closest('.nav-menu')?.querySelector('[aria-expanded="true"]')
      if (!pane.current.contains(at) && (menu || keepsEscape(at))) return
      event.preventDefault()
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
  // On a phone he is in the middle of the tabs, and the conversation fills the screen.
  if (phone) return null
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
      <span className={`ljos-bubble${met ? '' : ' says'}`} aria-hidden="true">
        {met ? '…' : 'Hello there'}
      </span>
      <Ljos state={home?.ljos?.state ?? 'listening'} glow={home?.ljos?.glow ?? 0.3} size={104} decorative />
    </button>
  )
}
