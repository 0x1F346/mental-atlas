import { type ReactNode, useCallback, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'

import type { Home } from '../api/client'
import { useAuth } from '../auth'
import { Icon, type IconName } from '../icons'
import Ljos from '../ljos/Ljos'
import { tick } from '../native/touch'
import SignOut from '../recording/SignOut'
import { useDrone } from '../sound/context'
import { WAYS } from './AddMenu'
import type { MenuLink } from './NavMenu'
import { ACT, isAt, type Place, UNDERSTAND, YOURS } from './places'
import Sheet from './Sheet'
import { FROM_TOP } from './trail'

interface Props {
  home: Home | null
  /** The few things that are for today. */
  today: MenuLink[]
  /** How many sources wait in Review. */
  waiting: number
  adding: boolean
  onAdd: () => void
  onTalk: () => void
  /** Back to the atlas as it was left, from a page that lies over it. */
  toAtlas: () => void
}

type Open = 'today' | 'more' | null

const REVIEW = [{ to: '/review' }]
const MORE = [...UNDERSTAND, ...ACT, ...YOURS, { to: '/atlas' }]

/**
 * The foot of a phone's screen (D-182). Ljós is in the middle of it, as he is of the app.
 * The atlas is always one press away, and so is everything else, in a sheet.
 */
export default function TabBar({ home, today, waiting, adding, onAdd, onTalk, toAtlas }: Props) {
  const { pathname } = useLocation()
  const [open, setOpen] = useState<Open>(null)
  // A sheet is put away by going anywhere, as by Android's own way back.
  const [at, setAt] = useState(pathname)
  if (at !== pathname) {
    setAt(pathname)
    setOpen(null)
  }
  const close = useCallback(() => setOpen(null), [])

  const onAtlas = pathname === '/atlas'
  const here = open ?? (adding ? 'add' : onAtlas ? 'atlas' : isAt(pathname, REVIEW) ? 'today' : isAt(pathname, WAYS) ? 'add' : isAt(pathname, MORE) ? 'more' : null)
  const met = home?.ljos?.met ?? true

  function tab(name: string, icon: IconName, label: string, press: () => void, says?: string, mark?: ReactNode) {
    return (
      <button
        type="button"
        className={`tab tab-${name}`}
        data-here={here === name || undefined}
        aria-haspopup="dialog"
        aria-expanded={open === name || (name === 'add' && adding)}
        aria-label={says}
        onClick={() => {
          tick()
          press()
        }}
      >
        <span className="tab-icon">
          <Icon name={icon} size={23} />
          {mark}
        </span>
        <span className="tab-name">{label}</span>
      </button>
    )
  }

  return (
    <>
      <nav className="tabbar no-print" aria-label="Main">
        <Link
          to="/atlas"
          state={{ universe: true }}
          className="tab tab-atlas"
          data-here={here === 'atlas' || undefined}
          aria-current={onAtlas ? 'page' : undefined}
          onClick={(event) => {
            tick()
            setOpen(null)
            // From a page, back to the atlas as it was left. On the atlas, out to the whole of it.
            if (onAtlas) return
            event.preventDefault()
            toAtlas()
          }}
        >
          <span className="tab-icon">
            <Icon name="constellation" size={23} />
          </span>
          <span className="tab-name">Atlas</span>
        </Link>
        {tab(
          'today',
          'today',
          'Today',
          () => setOpen('today'),
          waiting > 0 ? 'Today, something waits for you in Review' : undefined,
          (waiting > 0 || today.length > 0) && <span className="tab-mark" aria-hidden="true" />,
        )}
        <button type="button" className="tab tab-ljos" aria-label={met ? 'Talk with Ljós' : 'Meet Ljós'} aria-haspopup="dialog" onClick={onTalk}>
          {!met && (
            <span className="ljos-bubble says" aria-hidden="true">
              Hello there
            </span>
          )}
          <Ljos state={home?.ljos?.state ?? 'listening'} glow={home?.ljos?.glow ?? 0.3} size={62} decorative />
        </button>
        {tab('add', 'plus', 'Add', onAdd, 'Add to your atlas')}
        {tab('more', 'more', 'More', () => setOpen('more'))}
      </nav>
      {open === 'today' && (
        <Sheet title="Today" onClose={close}>
          <ul className="sheet-list">
            <li>
              <Link to="/review" state={FROM_TOP} className="sheet-row">
                <Icon name="supports" size={22} />
                <span>
                  <span className="sheet-row-name">Review</span>
                  <span className="sheet-row-says">
                    {waiting === 0
                      ? 'Nothing waits for you here.'
                      : waiting === 1
                        ? 'What was found in one source waits for your eye.'
                        : `What was found in ${waiting} sources waits for your eye.`}
                  </span>
                </span>
              </Link>
            </li>
            {today.map((link, index) => (
              <li key={`${link.to}:${index}`}>
                <Link to={link.to} state={FROM_TOP} className="sheet-row">
                  <Icon name={WAYS.find((way) => link.to.startsWith(way.to))?.icon ?? 'today'} size={22} />
                  <span>
                    <span className="sheet-row-name">{link.label}</span>
                    {link.says && <span className="sheet-row-says">{link.says}</span>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      {open === 'more' && <More onClose={close} />}
    </>
  )
}

function Tiles({ name, places }: { name: string; places: Place[] }) {
  const { pathname } = useLocation()
  return (
    <section aria-label={name}>
      <h3>{name}</h3>
      <ul className="sheet-tiles">
        {places.map((place) => (
          <li key={place.to}>
            <Link to={place.to} state={FROM_TOP} aria-current={isAt(pathname, [place]) ? 'page' : undefined}>
              <Icon name={place.icon} size={22} />
              <span className="sheet-row-name">{place.label}</span>
              <span className="sheet-row-says">{place.says}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function More({ onClose }: { onClose: () => void }) {
  const { me } = useAuth()
  const music = useDrone()
  return (
    <Sheet title={me?.name ?? 'More'} onClose={onClose}>
      <Tiles name="Understand" places={UNDERSTAND} />
      <Tiles name="Act" places={ACT} />
      <section aria-label="You">
        <h3>You</h3>
        <ul className="sheet-round">
          {YOURS.map((place) => (
            <li key={place.to}>
              <Link to={place.to} state={FROM_TOP}>
                <span className="sheet-round-icon">
                  <Icon name={place.icon} size={22} />
                </span>
                {place.label}
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <div className="sheet-foot">
        {music && (
          <button type="button" className="quiet" aria-pressed={music.playing} onClick={music.toggle}>
            <Icon name={music.playing ? 'sound' : 'note'} size={18} />
            {music.playing ? 'Music on' : 'Music off'}
          </button>
        )}
        <SignOut />
      </div>
    </Sheet>
  )
}
