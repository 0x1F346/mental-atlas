import { useEffect, useState } from 'react'

import { api, unwrap, type BlindSpot, type PatternDetail, type Tension } from '../api/client'
import { BlindSpotCard, PatternCard, TensionCard, type OpenQuotes } from '../atlas/DerivedCards'
import { Icon } from '../icons'
import AskLjos from '../ljos/AskLjos'
import type { DerivedKind } from './types'

const TITLES: Record<DerivedKind, string> = { pattern: 'Pattern', tension: 'Tension', blind_spot: 'Blind spot' }

type Loaded =
  | { kind: 'pattern'; id: string; item: PatternDetail }
  | { kind: 'tension'; id: string; item: Tension }
  | { kind: 'blind_spot'; id: string; item: BlindSpot }

async function load(kind: DerivedKind, id: string): Promise<Loaded | null> {
  if (kind === 'pattern') {
    const item = unwrap(await api.GET('/api/v1/patterns/{pattern_id}', { params: { path: { pattern_id: id } } }))
    return { kind, id, item }
  }
  if (kind === 'tension') {
    const item = unwrap(await api.GET('/api/v1/tensions')).find((one) => one.id === id)
    return item ? { kind, id, item } : null
  }
  const item = unwrap(await api.GET('/api/v1/blind-spots')).find((one) => one.id === id)
  return item ? { kind, id, item } : null
}

interface Props {
  kind: DerivedKind
  id: string
  onOpen: OpenQuotes
  onClose: () => void
}

/** The card of a pattern, tension or blind spot chosen on the map. */
export default function DerivedPanel({ kind, id, onOpen, onClose }: Props) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [failed, setFailed] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    load(kind, id)
      .then((result) => {
        if (cancelled) return
        if (result) setLoaded(result)
        else setFailed(id)
      })
      .catch(() => !cancelled && setFailed(id))
    return () => {
      cancelled = true
    }
  }, [kind, id])

  const shown = loaded && loaded.id === id ? loaded : null
  return (
    <aside className="evidence-panel derived-panel" aria-label={TITLES[kind]}>
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind">Worked out from your atlas</p>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
            <Icon name="close" size={20} />
          </button>
        </div>
      </header>
      {failed === id && (
        <p role="alert" className="error">
          Could not load this.
        </p>
      )}
      {shown?.kind === 'pattern' && <PatternCard pattern={shown.item} detail={shown.item} startOpen onOpen={onOpen} />}
      {shown?.kind === 'tension' && <TensionCard tension={shown.item} onOpen={onOpen} />}
      {shown?.kind === 'blind_spot' && <BlindSpotCard spot={shown.item} onOpen={onOpen} />}
      {shown && (
        <p className="panel-bring">
          <AskLjos
            kind="derived"
            id={shown.id}
            name={shown.item.name}
            sure={shown.item.status === 'observed' ? 'an observation' : 'a guess'}
          />
        </p>
      )}
    </aside>
  )
}
