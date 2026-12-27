import { use, useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { api, type Home } from './api/client'

import DeletedPage from './atlas/DeletedPage'
import NotedPage from './atlas/NotedPage'
import PatternsPage from './atlas/PatternsPage'
import UnsortedPage from './atlas/UnsortedPage'
import { AuthProvider, useAuth } from './auth'
import CheckInPage from './checkin/CheckInPage'
import { useSky } from './cosmos/context'
import { SkyProvider } from './cosmos/Sky'
import { MEDICATION } from './features'
import { Icon } from './icons'
import EntryPage from './journal/EntryPage'
import JournalPage from './journal/JournalPage'
import { AskContext, type Subject } from './ljos/ask'
import LjosDock from './ljos/LjosDock'
import TalkPage from './ljos/TalkPage'
import MapPage from './map/MapPage'
import type { MapDocument } from './map/types'
import MedicationExportPage from './medication/ExportPage'
import MedicationPage from './medication/MedicationPage'
import PlanPage from './plan/PlanPage'
import QualityPage from './review/QualityPage'
import ReviewPage from './review/ReviewPage'
import ReviewQueuePage from './review/ReviewQueuePage'
import RecordingLight from './recording/RecordingLight'
import RecordingProvider from './recording/RecordingProvider'
import RecordPage from './recording/RecordPage'
import LanguagePage from './settings/LanguagePage'
import ProfilePage from './settings/ProfilePage'
import SettingsPage from './settings/SettingsPage'
import AddMenu from './shell/AddMenu'
import NavMenu, { type MenuLink } from './shell/NavMenu'
import PersonMenu from './shell/PersonMenu'
import Over from './shell/Over'
import ExperimentPage from './experiments/ExperimentPage'
import ExperimentsPage from './experiments/ExperimentsPage'
import JourneyPage from './journeys/JourneyPage'
import JourneysPage from './journeys/JourneysPage'
import SessionScreen from './journeys/SessionScreen'
import LibraryPage from './library/LibraryPage'
import NetworkPage from './network/NetworkPage'
import PeriodReviewPage from './reviews/PeriodReviewPage'
import ReviewsPage from './reviews/ReviewsPage'
import QuestionsPage from './questions/QuestionsPage'
import PracticesPage from './practices/PracticesPage'
import SignalsPage from './signals/SignalsPage'
import { musicWanted } from './sound/choice'
import { DroneContext } from './sound/context'
import { MusicButton, MusicProvider } from './sound/Music'
import AddSourcePage from './sources/AddSourcePage'
import LoginPage from './sources/LoginPage'
import SourcePage from './sources/SourcePage'
import TrialsPage from './sources/TrialsPage'
import SourcesPage from './sources/SourcesPage'
import BriefPage from './therapy/BriefPage'
import { formatWhen, localToday } from './therapy/labels'
import { FROM_TOP, useTrail } from './shell/trail'
import Hints from './teach/Hints'
import HowPage from './teach/HowPage'
import TherapyPage from './therapy/TherapyPage'
import TimelinePage from './timeline/TimelinePage'

// What is in the top bar beside the atlas itself (D-130). Everything that adds to the
// atlas is behind one button. The other places are in two short menus until each is redone.
const UNDERSTAND: MenuLink[] = [
  { to: '/atlas/timeline', label: 'Timeline', says: 'Mood, body signals and events, side by side' },
  { to: '/reviews', label: 'Looking back', says: 'A week or a month: what came up, what changed' },
  { to: '/atlas/patterns', label: 'Patterns', says: 'What repeats, pulls apart, or goes unseen' },
  { to: '/atlas/network', label: 'Network', says: 'The same runes, drawn by their connections' },
]
const ACT: MenuLink[] = [
  { to: '/practices', label: 'Practices', says: 'Breathing, grounding, and ones of your own' },
  { to: '/journeys', label: 'Journeys', says: 'Prepare, sit, and take in the days after' },
  { to: '/experiments', label: 'Experiments', says: 'Try something for a while and watch a measure' },
  { to: '/library', label: 'Library', says: 'Books, talks and passages you kept' },
]

/** Alt+L opens the conversation with Ljós from anywhere, the keyboard way to him in the corner. */
function useLjosShortcut(toggle: () => void) {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.altKey && !event.ctrlKey && !event.metaKey && event.code === 'KeyL') {
        event.preventDefault()
        toggle()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggle])
}

const IN_SESSION = /^\/journeys\/[^/]+\/session\/?$/

/** What opened the atlas on something, once. Coming back to the atlas does not open it again. */
const ONCE = ['node', 'edge', 'arriving', 'constellation']

function Shell() {
  const { me, loading } = useAuth()
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  // The atlas is under every page (D-135). Any other page lies over it, and putting that
  // page away returns to the atlas at the address it was left at.
  const onAtlas = pathname === '/atlas'
  const [atlasSearch, setAtlasSearch] = useState(onAtlas ? search : '')
  if (onAtlas && atlasSearch !== search) setAtlasSearch(search)
  const toAtlas = useCallback(() => {
    const kept = new URLSearchParams(atlasSearch)
    for (const key of ONCE) kept.delete(key)
    const text = kept.toString()
    navigate({ pathname: '/atlas', search: text ? `?${text}` : '' })
  }, [atlasSearch, navigate])
  // The cross and Escape go back one step the way the owner came: to the page before this
  // one, or to the sheet that adds (D-170).
  const step = useTrail()
  const goBack = () => {
    if (!step) return
    if (step.step === 'add') {
      toAtlas()
      setAdding(true)
    } else navigate(step.step)
  }
  const sky = useSky()
  // In session there is one still screen: no navigation, no Ljós, no sky, nothing else to tap.
  const inSession = me !== null && IN_SESSION.test(pathname)
  // The sheet that adds to the atlas, and the window Ljós talks in.
  const [adding, setAdding] = useState(false)
  const [talking, setTalking] = useState(false)
  // What the atlas holds, for the hints that explain it.
  const [atlas, setAtlas] = useState<MapDocument | null>(null)
  // What the owner asked him about from its card, until they take it off (D-149).
  const [subject, setSubject] = useState<Subject | null>(null)
  const ask = useCallback((about: Subject) => {
    setSubject(about)
    setTalking(true)
  }, [])
  // He is on every page but his own, where the conversation already is, and never in session.
  const docked = me !== null && !inSession && !pathname.startsWith('/talk')
  const toggleTalk = useCallback(() => {
    if (docked) setTalking((open) => !open)
  }, [docked])
  useLjosShortcut(toggleTalk)
  const openTalk = useCallback(() => setTalking(true), [])
  const openAdd = useCallback(() => setAdding(true), [])
  // How many sources wait for the owner's eye before they reach the atlas, and what today
  // holds: how Ljós is, and the few things that are for today. Both are looked at again on
  // every page, so that what was just done is no longer offered.
  const [waiting, setWaiting] = useState(0)
  const [home, setHome] = useState<Home | null>(null)
  const signedIn = me !== null
  useEffect(() => {
    if (!signedIn || inSession) return
    let cancelled = false
    api
      .GET('/api/v1/review')
      .then((result) => !cancelled && setWaiting(result.data?.length ?? 0))
      .catch(() => undefined)
    // When this device's day began, so "today's check-in" means the owner's today.
    const dayStart = new Date()
    dayStart.setHours(0, 0, 0, 0)
    api
      .GET('/api/v1/home', { params: { query: { day_start: dayStart.toISOString(), today: localToday() } } })
      .then((result) => !cancelled && result.data && setHome(result.data))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [signedIn, inSession, pathname])
  // Medication is away for now.
  const today: MenuLink[] = (home?.cards ?? [])
    .filter((card) => MEDICATION || !card.href.startsWith('/medication'))
    .map((card) => ({ to: card.href, label: card.title, says: card.detail ?? (card.at ? formatWhen(card.at) : null) }))
  useEffect(() => (inSession ? sky?.sleep() : undefined), [inSession, sky])
  // The music plays unless the owner turned it off (D-125). It ends with a sign-out and
  // when a session begins, and after the session it is there again.
  const drone = use(DroneContext)
  const over = inSession || (!loading && !me)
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
  // One provider for both, so that a journey does not end what is being recorded.
  if (inSession)
    return (
      <RecordingProvider>
        <Outlet />
      </RecordingProvider>
    )
  return (
    <RecordingProvider>
      <header className="topbar">
        {/* From anywhere, to the whole of the atlas: a page is put away and the view steps out (D-139). */}
        <Link to="/atlas" state={{ universe: true }} className="brand" aria-label="Mental Atlas: your atlas">
          <svg viewBox="0 0 28 28" aria-hidden="true">
            <circle cx="14" cy="14" r="12" fill="none" stroke="var(--accent)" strokeWidth="1" strokeDasharray="2 4" />
            <circle cx="14" cy="14" r="7" fill="none" stroke="var(--accent)" strokeWidth="1.2" />
            <circle cx="14" cy="14" r="2.6" fill="var(--accent)" />
          </svg>
          <span className="brand-name">Mental Atlas</span>
        </Link>
        <button
          type="button"
          className="add-button"
          aria-label="Add to your atlas"
          aria-haspopup="dialog"
          aria-expanded={adding}
          title="Check in, write, or add a session"
          onClick={() => setAdding(true)}
        >
          <Icon name="plus" size={16} />
          <span>
            Add<span className="add-long"> to your atlas</span>
          </span>
        </button>
        <nav aria-label="Main">
          {today.length > 0 && <NavMenu label="For today" links={today} count={today.length} />}
          <NavLink to="/review" state={FROM_TOP} className="nav-review" title="What was found in what you added, for you to check before it reaches your atlas">
            Review
            {waiting > 0 && (
              <span className="nav-count" aria-label={`${waiting} waiting`}>
                {waiting}
              </span>
            )}
          </NavLink>
          <NavMenu label="Understand" links={UNDERSTAND} />
          <NavMenu label="Act" links={ACT} />
        </nav>
        <div className="topbar-end">
          <RecordingLight />
          <NavLink to="/plan" state={FROM_TOP} className="plan-link">
            Bad Day Plan
          </NavLink>
          <PersonMenu />
        </div>
      </header>
      <AskContext value={ask}>
        <MapPage away={!onAtlas} onLoaded={setAtlas} onTalk={openTalk} onAdd={openAdd} />
      </AskContext>
      {onAtlas && !talking && !adding && atlas && <Hints atlas={atlas} waiting={waiting} />}
      <div className={`over-veil${onAtlas ? '' : ' on'}`} aria-hidden="true" />
      {!onAtlas && (
        <Over onClose={toAtlas} back={step && { to: step.to, go: goBack }}>
          <Outlet />
        </Over>
      )}
      {/* On the atlas it is with the zoom buttons. Over it, it is there while it plays, to turn it off. */}
      {!onAtlas && <MusicButton whilePlaying className="glass music-corner no-print" />}
      {docked && (
        <LjosDock home={home} open={talking} onOpen={setTalking} subject={subject} onSubjectOff={() => setSubject(null)} />
      )}
      {adding && <AddMenu onClose={() => setAdding(false)} />}
    </RecordingProvider>
  )
}

/** The atlas is home. Whatever was asked of it by address is still asked. */
function ToAtlas() {
  const { search } = useLocation()
  return <Navigate to={{ pathname: '/atlas', search }} replace />
}

export default function App() {
  return (
    <SkyProvider>
      <MusicProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<Shell />}>
                <Route path="/" element={<ToAtlas />} />
                <Route path="/talk/:conversationId?" element={<TalkPage />} />
                <Route path="/check-in" element={<CheckInPage />} />
                <Route path="/journal" element={<JournalPage />} />
                <Route path="/journal/:entryId" element={<EntryPage />} />
                <Route path="/record" element={<RecordPage />} />
                <Route path="/questions" element={<QuestionsPage />} />
                <Route path="/plan" element={<PlanPage />} />
                <Route path="/therapy" element={<TherapyPage />} />
                {MEDICATION && <Route path="/medication" element={<MedicationPage />} />}
                {MEDICATION && <Route path="/medication/history" element={<MedicationExportPage />} />}
                <Route path="/signals/:key?" element={<SignalsPage />} />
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
                {/* The atlas itself is drawn by the shell, under every page. */}
                <Route path="/atlas" element={null} />
                <Route path="/sources" element={<SourcesPage />} />
                <Route path="/sources/new" element={<AddSourcePage />} />
                <Route path="/sources/:sourceId" element={<SourcePage />} />
                <Route path="/sources/:sourceId/trials" element={<TrialsPage />} />
                <Route path="/review" element={<ReviewQueuePage />} />
                <Route path="/review/quality" element={<QualityPage />} />
                <Route path="/review/:sourceId" element={<ReviewPage />} />
                <Route path="/atlas/deleted" element={<DeletedPage />} />
                <Route path="/atlas/noted" element={<NotedPage />} />
                <Route path="/atlas/patterns" element={<PatternsPage />} />
                <Route path="/atlas/timeline" element={<TimelinePage />} />
                <Route path="/atlas/unsorted" element={<UnsortedPage />} />
                <Route path="/how" element={<HowPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/language" element={<LanguagePage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </MusicProvider>
    </SkyProvider>
  )
}
