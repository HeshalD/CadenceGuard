import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Splash from './components/Splash'
import PlusSpin from './components/PlusSpin'
import Logo from './components/Logo'
import Landing from './pages/Landing'
import { AuthProvider } from './platform/auth/AuthProvider'
import { lastPortalPath } from './platform/auth/portals'
import { RequireAuth } from './platform/auth/RequireAuth'
import './App.css'

// The monitoring dashboard (TypeScript + Recharts) loads only when visited.
const Dashboard = lazy(() => import('./dashboard/Dashboard'))
// Sign-in and account pages load only when visited.
const Login = lazy(() => import('./platform/auth/Login'))
const ChangePassword = lazy(() => import('./platform/auth/ChangePassword'))
const Users = lazy(() => import('./platform/auth/Users'))
const PumpsAdmin = lazy(() => import('./platform/pumps/Pumps'))
const Alerts = lazy(() => import('./platform/alerts/Alerts'))

function Home() {
  const [booting, setBooting] = useState(true)
  const [spinning, setSpinning] = useState(false)
  const onDone = useCallback(() => setBooting(false), [])
  const onExit = useCallback(() => setSpinning(true), [])
  const onSpinEnd = useCallback(() => setSpinning(false), [])

  // No scrolling behind the splash.
  useEffect(() => {
    document.documentElement.style.overflow = booting ? 'hidden' : ''
  }, [booting])

  return (
    <>
      <PlusSpin active={spinning} onEnd={onSpinEnd} />
      {booting && <Splash onDone={onDone} onExit={onExit} />}
      <main className={`app${booting ? ' app--hidden' : ''}`}>
        <Landing ready={!booting} />
      </main>
    </>
  )
}

// The old single /login address now leads to the sign-in page this browser used last (default: viewer).
function LoginRedirect() {
  const location = useLocation()
  return <Navigate to={lastPortalPath()} replace state={location.state} />
}

function Loading() {
  return (
    <div className="app-loading" role="status" aria-label="Loading">
      <Logo size={64} loading />
    </div>
  )
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<LoginRedirect />} />
          {/* One sign-in page per role; the server admits only that role on each. */}
          <Route
            path="/user"
            element={
              <Suspense fallback={<Loading />}>
                <Login role="viewer" />
              </Suspense>
            }
          />
          <Route
            path="/operator"
            element={
              <Suspense fallback={<Loading />}>
                <Login role="operator" />
              </Suspense>
            }
          />
          <Route
            path="/admin"
            element={
              <Suspense fallback={<Loading />}>
                <Login role="admin" />
              </Suspense>
            }
          />
          <Route
            path="/dashboard/*"
            element={
              <RequireAuth>
                <Suspense fallback={<Loading />}>
                  <Dashboard />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route
            path="/alerts"
            element={
              <RequireAuth>
                <Suspense fallback={<Loading />}>
                  <Alerts />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route
            path="/account/password"
            element={
              <RequireAuth>
                <Suspense fallback={<Loading />}>
                  <ChangePassword />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route
            path="/admin/users"
            element={
              <RequireAuth role="admin" loginPath="/admin">
                <Suspense fallback={<Loading />}>
                  <Users />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route
            path="/admin/pumps"
            element={
              <RequireAuth role="admin" loginPath="/admin">
                <Suspense fallback={<Loading />}>
                  <PumpsAdmin />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route path="*" element={<Home />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
