import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, unwrap, type SignalSeries } from '../api/client'
import { Icon } from '../icons'
import AddValue from './AddValue'
import BringFile from './BringFile'
import Imports from './Imports'
import { spanLine } from './labels'
import SignalCard from './SignalCard'
import SignalPage from './SignalPage'
import { useSaving } from './useSaving'

/**
 * Body signals (plan v2 section 9.6): measures the owner enters or brings in from a
 * file of their own. A card for each one, and a page behind each card (D-178). It shows
 * what was recorded and draws no conclusion from it.
 */
export default function SignalsPage() {
  const { key } = useParams()
  const [series, setSeries] = useState<SignalSeries[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const [open, setOpen] = useState<'value' | 'file' | null>(null)
  const [sent, setSent] = useState(0)
  const { busy, error, run } = useSaving()
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/signals')
      .then((result) => {
        if (cancelled) return
        setSeries(unwrap(result).series)
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  const show = (row: SignalSeries) =>
    run(async () => {
      unwrap(await api.PATCH('/api/v1/signals/{key}', { params: { path: { key: row.key } }, body: { visible: true } }))
      refresh()
    })

  const one = key ? series?.find((row) => row.key === key) : undefined
  const cards = series?.filter((row) => row.visible) ?? []
  const others = series?.filter((row) => !row.visible) ?? []
  return (
    <main className="page therapy-page signals-page">
      {one ? (
        <SignalPage key={one.key} series={one} version={version} onChange={refresh} onAdd={() => setOpen('value')} />
      ) : key && series ? (
        <>
          <h1>Body signals</h1>
          <p className="muted">
            That measure is not here. <Link to="/signals">See the ones you have</Link>
          </p>
        </>
      ) : (
        !key && (
          <>
            <h1>Body signals</h1>
            <p className="lede">Sleep, steps, heart rate and anything else you measure.</p>
            <div className="signal-ways">
              <button type="button" onClick={() => setOpen('value')} disabled={!series}>
                <Icon name="plus" size={16} /> Add a value
              </button>
              <button type="button" className="quiet" onClick={() => setOpen('file')}>
                <Icon name="upload" size={16} /> Bring in a file
              </button>
            </div>
          </>
        )
      )}
      {(failed || error) && (
        <p role="alert" className="error">
          {error ?? 'Could not load this page.'}
        </p>
      )}
      {series && !key && (
        <>
          {cards.length > 0 && (
            <ul className="signal-cards" aria-label="Your measures">
              {cards.map((row) => (
                <li key={row.key}>
                  <SignalCard series={row} version={version} />
                </li>
              ))}
            </ul>
          )}
          {series.length === 0 && (
            <div className="signal-empty">
              <p>Each thing you measure gets a card here, with its latest value and how it has moved.</p>
              <p className="muted">Start with one value, or bring in the export of the Health app on your phone.</p>
            </div>
          )}
          {others.length > 0 && (
            <section aria-labelledby="signal-others-heading" className="signal-more">
              <h2 id="signal-others-heading">Also here, not shown</h2>
              <p className="muted">What a file brings waits here until you want to see it.</p>
              <ul className="signal-rows" aria-label="Measures that are not shown">
                {others.map((row) => (
                  <li key={row.key}>
                    <div>
                      <p>
                        <Link to={`/signals/${row.key}`}>{row.name}</Link>
                      </p>
                      <p className="muted">{spanLine(row)}</p>
                    </div>
                    <button type="button" className="quiet small" disabled={busy} onClick={() => show(row)}>
                      Show<span className="visually-hidden"> {row.name}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <Imports sent={sent} onRead={refresh} />
        </>
      )}
      {open === 'value' && series && <AddValue series={series} of={one?.key} onSaved={refresh} onClose={() => setOpen(null)} />}
      {open === 'file' && <BringFile onSent={() => setSent((value) => value + 1)} onClose={() => setOpen(null)} />}
    </main>
  )
}
