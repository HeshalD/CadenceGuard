import { useSyncExternalStore } from 'react'

// One shared clock drives every drawn animation on the home screen (flowing water, waves, gauges). Only the
// components that call useClock() redraw on each tick, and it only runs while the home screen is showing.

let now = 0
let last = 0
let timer: ReturnType<typeof setInterval> | null = null
let pausedUntil = 0
const subs = new Set<() => void>()

function tick() {
  const n = Date.now()
  if (n < pausedUntil) {
    last = n // no redraws while the page is being scrolled, so scrolling stays smooth
    return
  }
  now += Math.min(n - last, 100) / 1000
  last = n
  subs.forEach((f) => f())
}

export function startClock() {
  if (timer) return
  last = Date.now()
  timer = setInterval(tick, 1000 / 12)
}

/** Hold the animations still for a moment (called while the page is scrolling). */
export function pauseClock(ms: number) {
  pausedUntil = Date.now() + ms
}

export function stopClock() {
  if (timer) clearInterval(timer)
  timer = null
}

/** Seconds of animation time. */
export function useClock(): number {
  return useSyncExternalStore(
    (cb) => {
      subs.add(cb)
      return () => {
        subs.delete(cb)
      }
    },
    () => now,
  )
}

/** Where `t` is within a repeating `period` (0 to 1), after an optional start `delay`. */
export function phase(t: number, period: number, delay = 0): number {
  const x = (t - delay) / period
  return x - Math.floor(x)
}

export const smooth = (x: number) => x * x * (3 - 2 * x)

/** Value at progress `p` between keyframes [[progress, value], ...], eased between each pair. */
export function kf(p: number, stops: [number, number][], ease: (x: number) => number = smooth): number {
  if (p <= stops[0][0]) return stops[0][1]
  for (let i = 1; i < stops.length; i++) {
    const [p1, v1] = stops[i]
    if (p <= p1) {
      const [p0, v0] = stops[i - 1]
      return v0 + (v1 - v0) * ease((p - p0) / (p1 - p0))
    }
  }
  return stops[stops.length - 1][1]
}
