import { useEffect, useState } from 'react'
import Logo from './Logo'

const MIN_LOADING_MS = 2200
const REVEAL_MS = 3000
const EXIT_MS = 900

// loading -> reveal (wordmark appears) -> exit (fade to top) -> unmounted
export default function Splash({ onDone, onExit }) {
  const [phase, setPhase] = useState('loading')

  useEffect(() => {
    const minDelay = new Promise((r) => setTimeout(r, MIN_LOADING_MS))
    const fonts = document.fonts?.ready ?? Promise.resolve()
    Promise.all([minDelay, fonts]).then(() => setPhase('reveal'))
  }, [])

  useEffect(() => {
    if (phase === 'reveal') {
      const t = setTimeout(() => setPhase('exit'), REVEAL_MS)
      return () => clearTimeout(t)
    }
    if (phase === 'exit') {
      onExit?.()
      const t = setTimeout(onDone, EXIT_MS)
      return () => clearTimeout(t)
    }
  }, [phase, onDone, onExit])

  return (
    <div
      className={`cg-splash cg-splash--${phase}`}
      role="status"
      aria-label="Loading CadenceGuard"
    >
      <div className="cg-splash__group">
        <Logo size={120} loading={phase === 'loading'} />
        <div className="cg-splash__word">
          <span>CadenceGuard</span>
        </div>
      </div>
    </div>
  )
}
