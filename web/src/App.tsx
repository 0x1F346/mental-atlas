import { use, useEffect } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import DeletedPage from './atlas/DeletedPage'
import NotedPage from './atlas/NotedPage'
import PatternsPage from './atlas/PatternsPage'
import UnsortedPage from './atlas/UnsortedPage'
import { AuthProvider, useAuth } from './auth'
import CheckInPage from './checkin/CheckInPage'
import { useSky } from './cosmos/context'
import { SkyProvider } from './cosmos/Sky'
import HomePage from './home/HomePage'
import { Icon } from './icons'
import EntryPage from './journal/EntryPage'
import JournalPage from './journal/JournalPage'
import Ljos from './ljos/Ljos'
import TalkPage from './ljos/TalkPage'
import MapPage from './map/MapPage'
import MedicationExportPage from './medication/ExportPage'
import MedicationPage from './medication/MedicationPage'
import PlanPage from './plan/PlanPage'
import QualityPage from './review/QualityPage'
import ReviewPage from './review/ReviewPage'
import ReviewQueuePage from './review/ReviewQueuePage'
import SettingsPage from './settings/SettingsPage'
import ExperimentPage from './experiments/ExperimentPage'
import ExperimentsPage from './experiments/ExperimentsPage'
import JourneyPage from './journeys/JourneyPage'
import JourneysPage from './journeys/JourneysPage'
import SessionScreen from './journeys/SessionScreen'
import LibraryPage from './library/LibraryPage'
import NetworkPage from './network/NetworkPage'
import PeriodReviewPage from './reviews/PeriodReviewPage'
import ReviewsPage from './reviews/ReviewsPage'
import PracticesPage from './practices/PracticesPage'
import SignalsPage from './signals/SignalsPage'
import { musicWanted } from './sound/choice'
import { DroneContext } from './sound/context'
import { MusicButton, MusicProvider } from './sound/Music'
import LoginPage from './sources/LoginPage'
import SourcePage from './sources/SourcePage'
import TrialsPage from './sources/TrialsPage'
import SourcesPage, { NoSourceOpen } from './sources/SourcesPage'
import BriefPage from './therapy/BriefPage'
import TherapyPage from './therapy/TherapyPage'
import TimelinePage from './timeline/TimelinePage'

// The three layers of tools (docs/LJOS.md section 10). A layer appears once it has a tool.
const LAYERS: { name: string; links: { to: string; label: string }[] }[] = [
  {
    name: 'Capture',
    links: [
      { to: '/check-in', label: 'Check-in' },
      { to: '/journal', label: 'Journal' },
      { to: '/therapy', label: 'Therapy' },
      { to: '/medication', label: 'Medication' },
      { to: '/signals', label: 'Body signals' },
      { to: '/sources', label: 'Sources' },
      { to: '/review', label: 'Review' },
    ],
  },
  {
    name: 'Understand',
    links: [
      { to: '/atlas', label: 'Atlas' },
      { to: '/atlas/timeline', label: 'Timeline' },
      { to: '/atlas/network', label: 'Network' },
      { to: '/reviews', label: 'Looking back' },
    ],
  },
  {
    name: 'Act',
    links: [
      { to: '/practices', label: 'Practices' },
      { to: '/journeys', label: 'Journeys' },
      { to: '/experiments', label: 'Experiments' },
      { to: '/library', label: 'Library' },
    ],
  },
]

/** Alt+L opens the conversation with Ljós from anywhere, the keyboard way to the corner link. */
function useLjosShortcut() {
  const navigate = useNavigate()
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.altKey && !event.ctrlKey && !event.metaKey && event.code === 'KeyL') {
        event.preventDefault()
        navigate('/talk')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [navigate])
}

const IN_SESSION = /^\/journeys\/[^/]+\/session\/?$/

function Shell() {
  const { me, loading, signOut } = useAuth()
  const { pathname } = useLocation()
  const sky = useSky()
  useLjosShortcut()
  // In session there is one still screen: no navigation, no Ljós, no sky, nothing else to tap.
  const inSession = me !== null && IN_SESSION.test(pathname)
  useEffect(() => (inSession ? sky?.sleep() : undefined), [inSession, sky])
  // The music plays unless the owner turned it off (D-125). It ends with a sign-out and
  // when a session begins, and after the session it is there again.
  const drone = use(DroneContext)
  const over = inSession || (!loading && !me)
  const signedIn = me !== null
  useEffect(() => {
    if (!drone) return
    if (over) {
      drone.stop()
      return
    }
    if (!signedIn) return
    let cancelled = false
    void musicWanted().then((wanted) => {
      if (wanted && !cancelled) drone.start()
    })
    return () => {
      cancelled = true
    }
  }, [over, signedIn, drone])
  if (loading) return <main aria-busy="true" />
  if (!me) return <LoginPage />
  if (inSession) return <Outlet />
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          <svg viewBox="0 0 28 28" aria-hidden="true">
            <circle cx="14" cy="14" r="12" fill="none" stroke="var(--accent)" strokeWidth="1" strokeDasharray="2 4" />
            <circle cx="14" cy="14" r="7" fill="none" stroke="var(--accent)" strokeWidth="1.2" />
            <circle cx="14" cy="14" r="2.6" fill="var(--accent)" />
          </svg>
          <span className="brand-name">Mental Atlas</span>
        </Link>
        <nav aria-label="Main">
          {LAYERS.filter((layer) => layer.links.length > 0).map((layer) => (
            <div key={layer.name} className="nav-layer" role="group" aria-label={layer.name} title={layer.name}>
              {layer.links.map((link) => (
                <NavLink key={link.to} to={link.to} end={link.to === '/atlas'}>
                  {link.label}
                </NavLink>
              ))}
            </div>
          ))}
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <div className="topbar-end">
          {pathname !== '/' && !pathname.startsWith('/talk') && (
            <Link to="/talk" className="ljos-corner" aria-label="Talk with Ljós" title="Talk with Ljós (Alt+L)" aria-keyshortcuts="Alt+L">
              <Ljos size={36} decorative />
            </Link>
          )}
          <Link to="/plan" className="plan-link">
            Bad-day plan
          </Link>
          <span className="private">
            <Icon name="lock" size={15} />
            <span className="private-text">Private to you</span>
          </span>
          <button type="button" className="quiet small" onClick={signOut}>
            Sign out
          </button>
        </div>
      </header>
      <Outlet />
      {/* On the atlas it is over the zoom buttons. Elsewhere it is there while it plays, to turn it off. */}
      {pathname !== '/atlas' && <MusicButton whilePlaying className="glass music-corner no-print" />}
    </>
  )
}

export default function App() {
  return (
    <SkyProvider>
      <MusicProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<Shell />}>
                <Route path="/" element={<HomePage />} />
                <Route path="/talk/:conversationId?" element={<TalkPage />} />
                <Route path="/check-in" element={<CheckInPage />} />
                <Route path="/journal" element={<JournalPage />} />
                <Route path="/journal/:entryId" element={<EntryPage />} />
                <Route path="/plan" element={<PlanPage />} />
                <Route path="/therapy" element={<TherapyPage />} />
                <Route path="/medication" element={<MedicationPage />} />
                <Route path="/medication/history" element={<MedicationExportPage />} />
                <Route path="/signals" element={<SignalsPage />} />
                <Route path="/practices" element={<PracticesPage />} />
                <Route path="/journeys" element={<JourneysPage />} />
                <Route path="/journeys/:journeyId" element={<JourneyPage />} />
                <Route path="/journeys/:journeyId/session" element={<SessionScreen />} />
                <Route path="/experiments" element={<ExperimentsPage />} />
                <Route path="/library" element={<LibraryPage />} />
                <Route path="/atlas/network" element={<NetworkPage />} />
                <Route path="/reviews" element={<ReviewsPage />} />
                <Route path="/reviews/:reviewId" element={<PeriodReviewPage />} />
                <Route path="/experiments/:experimentId" element={<ExperimentPage />} />
                <Route path="/therapy/brief/:appointmentId" element={<BriefPage />} />
                <Route path="/atlas" element={<MapPage />} />
                <Route path="/sources" element={<SourcesPage />}>
                  <Route index element={<NoSourceOpen />} />
                  <Route path=":sourceId" element={<SourcePage />} />
                  <Route path=":sourceId/trials" element={<TrialsPage />} />
                </Route>
                <Route path="/review" element={<ReviewQueuePage />} />
                <Route path="/review/quality" element={<QualityPage />} />
                <Route path="/review/:sourceId" element={<ReviewPage />} />
                <Route path="/atlas/deleted" element={<DeletedPage />} />
                <Route path="/atlas/noted" element={<NotedPage />} />
                <Route path="/atlas/patterns" element={<PatternsPage />} />
                <Route path="/atlas/timeline" element={<TimelinePage />} />
                <Route path="/atlas/unsorted" element={<UnsortedPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </MusicProvider>
    </SkyProvider>
  )
}
