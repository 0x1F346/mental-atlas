import { Fragment, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap } from '../api/client'
import { Icon } from '../icons'
import AskLjos from '../ljos/AskLjos'
import Pager from '../shell/Pager'
import { formatDate, formatTime, KIND_LABELS } from '../sources/labels'
import { transcriptLink } from '../sources/transcriptLink'
import BringToTherapy from '../therapy/BringToTherapy'
import { CHAPTER_NAMES } from './chapters'
import Fold from './Fold'
import type { Chapter, EvidenceItem } from './types'
import { useItemChange } from './useItemChange'

const SPEAKERS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const
const PER_PAGE = 5
type Kind = EvidenceItem['source_kind']
type Order = 'newest' | 'oldest'

/** By when it was said. Quotes said at the same moment keep the order the API gave them. */
function inOrder(items: readonly EvidenceItem[], order: Order): EvidenceItem[] {
  const way = order === 'newest' ? -1 : 1
  return [...items].sort((a, b) => way * (Date.parse(a.said_at) - Date.parse(b.said_at)))
}

interface Props {
  items: EvidenceItem[]
  /** The chapter the map is on: what was said about it comes first. */
  chapter: Chapter | null
  /** Called once a quote has been taken off. */
  onRemoved: () => void
}

/** What was said, a page at a time, each quote traceable to its moment in a source. */
export default function Quotes({ items, chapter, onRemoved }: Props) {
  const [order, setOrder] = useState<Order>('newest')
  const [from, setFrom] = useState<Kind | ''>('')
  const [page, setPage] = useState(0)
  const audio = useRef<HTMLAudioElement>(null)
  const stopAt = useRef<number | null>(null)
  const [playing, setPlaying] = useState<string | null>(null)
  const [audioError, setAudioError] = useState(false)
  const removal = useItemChange()
  const [removing, setRemoving] = useState<string | null>(null)

  const kinds = [...new Set(items.map((item) => item.source_kind))]
  // A kind whose last quote was just taken off is no longer there to be chosen.
  const chosen = from && kinds.includes(from) ? from : ''
  const quotes = useMemo(
    () => inOrder(chosen ? items.filter((item) => item.source_kind === chosen) : items, order),
    [items, chosen, order],
  )
  const here = chapter ? quotes.filter((item) => item.chapters.includes(chapter)) : []
  const parted = chapter !== null && here.length > 0 && here.length < quotes.length
  const listed = parted ? [...here, ...quotes.filter((item) => !here.includes(item))] : quotes
  const pages = Math.max(1, Math.ceil(listed.length / PER_PAGE))
  const at = Math.min(page, pages - 1)
  const start = at * PER_PAGE
  const shown = listed.slice(start, start + PER_PAGE)
  const against = quotes.filter((item) => item.stance === 'contradicts').length

  /** The heading over a quote, where the quotes come in two parts and this one begins a part or a page. */
  function headingOver(index: number): string | null {
    if (!parted || !chapter) return null
    if (index === here.length) return 'About other times, or no time given'
    if (index !== start) return null
    return index < here.length ? `About ${CHAPTER_NAMES[chapter].toLowerCase()}` : 'About other times, or no time given'
  }

  async function removeQuote(item: EvidenceItem) {
    setRemoving(item.id)
    const applied = await removal.run(() =>
      api
        .DELETE('/api/v1/{kind}/{item_id}', { params: { path: { kind: 'evidence', item_id: item.id } } })
        .then(unwrap),
    )
    setRemoving(null)
    if (applied) onRemoved()
  }

  async function play(item: EvidenceItem) {
    const element = audio.current
    if (!element || !item.audio_media_id) return
    if (playing === item.id) {
      element.pause()
      setPlaying(null)
      return
    }
    try {
      if (element.dataset.mediaId !== item.audio_media_id) {
        // Signed links are short-lived, so one is fetched at the moment of playing.
        const link = unwrap(
          await api.GET('/api/v1/media/{media_id}/link', {
            params: { path: { media_id: item.audio_media_id } },
          }),
        )
        element.src = link.url
        element.dataset.mediaId = item.audio_media_id
      }
      stopAt.current = item.end_ms != null ? item.end_ms / 1000 + 0.4 : null
      element.currentTime = (item.start_ms ?? 0) / 1000
      await element.play()
      setPlaying(item.id)
      setAudioError(false)
    } catch {
      setAudioError(true)
      setPlaying(null)
    }
  }

  return (
    <Fold title="Quotes" name="quotes" count={items.length}>
      {items.length === 0 && <p className="muted">Nothing has been said about this yet.</p>}
      {items.length > 1 && (
        <div className="quotes-bar">
          <Pager page={at} pages={pages} onPage={setPage} of="quotes" />
          <select
            aria-label="Order of the quotes"
            value={order}
            onChange={(event) => {
              setOrder(event.target.value as Order)
              setPage(0)
            }}
          >
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
          {kinds.length > 1 && (
            <select
              aria-label="Where the quotes are from"
              value={chosen}
              onChange={(event) => {
                setFrom(event.target.value as Kind | '')
                setPage(0)
              }}
            >
              <option value="">All sources</option>
              {kinds.map((kind) => (
                <option key={kind} value={kind}>
                  {KIND_LABELS[kind]}
                </option>
              ))}
            </select>
          )}
        </div>
      )}
      {against > 0 && (
        <p className="muted quotes-sides">
          {quotes.length - against} support this · {against} {against === 1 ? 'contradicts' : 'contradict'} it
        </p>
      )}
      <audio
        ref={audio}
        onPause={() => setPlaying(null)}
        onTimeUpdate={(event) => {
          const element = event.currentTarget
          if (stopAt.current != null && element.currentTime >= stopAt.current) {
            element.pause()
            stopAt.current = null
          }
        }}
      />
      {audioError && (
        <p role="alert" className="error">
          The recording could not be played.
        </p>
      )}
      {removal.error && (
        <p role="alert" className="error">
          {removal.error.message}
        </p>
      )}
      {shown.length > 0 && (
        <ul className="quotes">
          {shown.map((item, index) => {
            const heading = headingOver(start + index)
            return (
              <Fragment key={item.id}>
                {heading && (
                  <li className="quotes-when" role="presentation">
                    <h4>{heading}</h4>
                  </li>
                )}
                <li className={`quote stance-${item.stance}`}>
                  <div className="quote-head">
                    <p className="quote-meta">
                      <span className={`speaker speaker-${item.speaker_role}`}>{SPEAKERS[item.speaker_role]}</span>
                      <span>{formatDate(item.said_at)}</span>
                      <span className="quote-source">
                        <Icon name={item.audio_media_id ? 'waveform' : 'page'} size={14} />
                        {item.source_title}
                      </span>
                    </p>
                    <p className="quote-tags">
                      <span className={`stance stance-${item.stance}`}>
                        <Icon name={item.stance === 'supports' ? 'supports' : 'contradicts'} size={14} />
                        {item.stance === 'supports' ? 'Supports' : 'Contradicts'}
                      </span>
                      <span className={`tag basis-${item.basis}`}>
                        {item.basis === 'explicit' ? 'Said directly' : 'Implied'}
                      </span>
                      {item.chapters.map((one) => (
                        <span key={one} className="tag about">
                          {CHAPTER_NAMES[one]}
                        </span>
                      ))}
                    </p>
                  </div>
                  <blockquote>“{item.quote}”</blockquote>
                  <div className="quote-actions">
                    <div className="quote-to">
                      {item.audio_media_id && (
                        <button type="button" className="play" onClick={() => play(item)}>
                          <span className="play-dot">
                            <Icon name={playing === item.id ? 'pause' : 'play'} size={14} />
                          </span>
                          {playing === item.id ? 'Pause' : `Play from ${formatTime(item.start_ms)}`}
                        </button>
                      )}
                      <Link
                        to={transcriptLink(item.source_id, item.segment_id, item.statement_id)}
                        className="to-transcript"
                      >
                        Open in transcript
                        <Icon name="arrow" size={15} />
                      </Link>
                      <button
                        type="button"
                        className="linklike muted"
                        onClick={() => removeQuote(item)}
                        disabled={removing !== null}
                      >
                        {removing === item.id ? 'Removing…' : 'Remove this quote'}
                      </button>
                    </div>
                    <div className="quote-with">
                      <BringToTherapy kind="statement" id={item.statement_id} name="this quote" />
                      <AskLjos kind="statement" id={item.statement_id} name={`“${item.quote}”`} />
                    </div>
                  </div>
                </li>
              </Fragment>
            )
          })}
        </ul>
      )}
    </Fold>
  )
}
