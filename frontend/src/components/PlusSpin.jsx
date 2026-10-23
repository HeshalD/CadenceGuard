import { useEffect, useRef } from 'react'

// Reusable "plus matrix spin": every plus in the background grid makes one
// full turn about its own center, as a wave rippling out from the screen
// center. Mount it with `active` to play once; `onEnd` fires when finished.
//
// The grid, color and stroke mirror the static body background in index.css
// (32px tile, plus centered in the tile, #d9d6ee, 1px), so while this canvas
// is shown it replaces the static pattern seamlessly.
const TILE = 32
const HALF = 3 // half the length of one plus arm
const COLOR = '#d9d6ee'
const SPIN_MS = 900 // one plus, one turn
const WAVE_MS = 700 // delay spread between center and farthest corner

const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

export default function PlusSpin({ active, onEnd }) {
  const ref = useRef(null)

  useEffect(() => {
    if (!active) return
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    const dpr = window.devicePixelRatio || 1
    const w = window.innerWidth
    const h = window.innerHeight
    canvas.width = w * dpr
    canvas.height = h * dpr
    ctx.scale(dpr, dpr)

    const cx = w / 2
    const cy = h / 2
    const maxDist = Math.hypot(cx, cy)
    const total = SPIN_MS + WAVE_MS
    const start = performance.now()
    let raf

    const frame = (now) => {
      const elapsed = now - start
      ctx.fillStyle = '#fff'
      ctx.fillRect(0, 0, w, h)
      ctx.strokeStyle = COLOR
      ctx.lineWidth = 1
      ctx.lineCap = 'round'

      for (let y = TILE / 2; y < h + TILE; y += TILE) {
        for (let x = TILE / 2; x < w + TILE; x += TILE) {
          const delay = (Math.hypot(x - cx, y - cy) / maxDist) * WAVE_MS
          const t = Math.min(Math.max((elapsed - delay) / SPIN_MS, 0), 1)
          const a = easeInOut(t) * Math.PI * 2
          const dx = Math.cos(a) * HALF
          const dy = Math.sin(a) * HALF
          ctx.beginPath()
          ctx.moveTo(x - dx, y - dy)
          ctx.lineTo(x + dx, y + dy)
          ctx.moveTo(x + dy, y - dx)
          ctx.lineTo(x - dy, y + dx)
          ctx.stroke()
        }
      }

      if (elapsed < total) raf = requestAnimationFrame(frame)
      else onEnd?.()
    }
    raf = requestAnimationFrame(frame)
    return () => cancelAnimationFrame(raf)
  }, [active, onEnd])

  if (!active) return null
  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      style={{
        position: 'fixed',
        inset: 0,
        width: '100vw',
        height: '100vh',
        zIndex: -1, // replaces the body pattern, beneath page content and splash
        pointerEvents: 'none',
      }}
    />
  )
}
