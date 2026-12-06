import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes } from 'react-router-dom'

import DeletedPage from './atlas/DeletedPage'
import { AuthProvider, useAuth } from './auth'
import { Icon } from './icons'
import MapPage from './map/MapPage'
import QualityPage from './review/QualityPage'
import ReviewPage from './review/ReviewPage'
import ReviewQueuePage from './review/ReviewQueuePage'
import SettingsPage from './settings/SettingsPage'
import LoginPage from './sources/LoginPage'
import SourcePage from './sources/SourcePage'
import TrialsPage from './sources/TrialsPage'
import SourcesPage, { NoSourceOpen } from './sources/SourcesPage'

function Shell() {
  const { me, loading, signOut } = useAuth()
  if (loading) return <main aria-busy="true" />
  if (!me) return <LoginPage />
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          <svg viewBox="0 0 28 28" aria-hidden="true">
            <circle cx="14" cy="14" r="12" fill="none" stroke="var(--accent)" strokeWidth="1" strokeDasharray="2 4" />
            <circle cx="14" cy="14" r="7" fill="none" stroke="var(--accent)" strokeWidth="1.2" />
            <circle cx="14" cy="14" r="2.6" fill="var(--accent)" />
          </svg>
          Mental Atlas
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Atlas
          </NavLink>
          <NavLink to="/sources">Sources</NavLink>
          <NavLink to="/review">Review</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <div className="topbar-end">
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
    </>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route path="/" element={<MapPage />} />
            <Route path="/sources" element={<SourcesPage />}>
              <Route index element={<NoSourceOpen />} />
              <Route path=":sourceId" element={<SourcePage />} />
              <Route path=":sourceId/trials" element={<TrialsPage />} />
            </Route>
            <Route path="/review" element={<ReviewQueuePage />} />
            <Route path="/review/quality" element={<QualityPage />} />
            <Route path="/review/:sourceId" element={<ReviewPage />} />
            <Route path="/atlas/deleted" element={<DeletedPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
