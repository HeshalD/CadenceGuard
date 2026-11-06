/** Length of a simple SVG path made of M, L, H, V and Q commands (absolute coordinates only). The pipe animations
 * need real lengths because React Native's SVG does not support the browser's `pathLength` shortcut. */
export function pathLength(d: string): number {
  const re = /([MLHVQ])([^MLHVQ]*)/g
  let x = 0
  let y = 0
  let len = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(d))) {
    const n = m[2].trim().split(/[\s,]+/).filter(Boolean).map(Number)
    switch (m[1]) {
      case 'M':
        ;[x, y] = n
        break
      case 'L':
        for (let i = 0; i < n.length; i += 2) {
          len += Math.hypot(n[i] - x, n[i + 1] - y)
          x = n[i]
          y = n[i + 1]
        }
        break
      case 'H':
        len += Math.abs(n[0] - x)
        x = n[0]
        break
      case 'V':
        len += Math.abs(n[0] - y)
        y = n[0]
        break
      case 'Q': {
        const [cx, cy, ex, ey] = n
        let px = x
        let py = y
        for (let s = 1; s <= 24; s++) {
          const t = s / 24
          const qx = (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * ex
          const qy = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ey
          len += Math.hypot(qx - px, qy - py)
          px = qx
          py = qy
        }
        x = ex
        y = ey
        break
      }
    }
  }
  return len
}
