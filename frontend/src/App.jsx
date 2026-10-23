import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Splash from './components/Splash'
import PlusSpin from './components/PlusSpin'
import Logo from './components/Logo'
import Landing from './pages/Landing'
import './App.css'

// The monitoring dashboard (TypeScript + Recharts) loads only when visited.
const Dashboard = lazy(() => import('./dashboard/Dashboard'))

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
      <Routes>
        <Route path="/" element={<Home />} />
        <Route
          path="/dashboard/*"
          element={
            <Suspense fallback={<Loading />}>
              <Dashboard />
            </Suspense>
          }
        />
        <Route path="*" element={<Home />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
