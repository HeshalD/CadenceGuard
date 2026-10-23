import { useState } from 'react'
import { VANES, DROP } from '../../components/logoPaths'

// The system architecture drawn as plumbing: four sources feed a manifold,
// drain into the fusion tank (B), get pumped by the ML engine (C), and come
// out at the dashboard (D) — and at someone's tap.
const INLETS = [
  { key: 'a1', x: 70, code: 'A1', label: 'Mechanical', select: 'a1', d: 'M70 58 V170 Q70 196 96 196 H280' },
  { key: 'a2', x: 210, code: 'A2', label: 'Water quality', select: 'a2', d: 'M210 58 V180 Q210 196 226 196 H280' },
  { key: 'rain', x: 350, code: 'RAIN', label: 'Weather API', select: 'b', d: 'M350 58 V180 Q350 196 334 196 H280', context: true },
  { key: 'logs', x: 490, code: 'LOGS', label: 'NWSDB repairs', select: 'b', d: 'M490 58 V170 Q490 196 464 196 H280', context: true },
]

// Downstream segments, with the delay at which the heartbeat pulse reaches them.
const TRUNK = [
  { key: 'drop', d: 'M280 196 V264', delay: 1.0 },
  { key: 'tc', d: 'M280 382 V436', delay: 1.9 },
  { key: 'cd', d: 'M330 486 H404 Q434 486 434 516 V542', delay: 2.5 },
  { key: 'tap', d: 'M230 486 H108 Q80 486 80 514 V548', delay: 2.5 },
]

const PIPES = [...INLETS, ...TRUNK]

// A seamless wave: one crest per `wl`, closed into a fillable body of water.
function wave(x0, y, len, wl = 60, amp = 5) {
  let d = `M${x0} ${y}`
  for (let x = 0; x < len; x += wl) d += ` q${wl / 4} ${-amp} ${wl / 2} 0 t${wl / 2} 0`
  return `${d} V${y + 140} H${x0} Z`
}

const FLANGES = [
  ...INLETS.map(({ x }) => [x - 13, 114, 26, 8]),
  [267, 226, 26, 8],
  [267, 405, 26, 8],
  [366, 473, 8, 26],
  [156, 473, 8, 26],
]

function activate(fn) {
  return {
    role: 'button',
    tabIndex: 0,
    onClick: fn,
    onKeyDown: (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        fn()
      }
    },
  }
}

export default function PipelineNetwork({ readings, onSelect }) {
  const [hover, setHover] = useState(null)

  return (
    <svg
      viewBox="0 0 560 650"
      className={`hx${hover ? ` is-hovering is-hover-${hover}` : ''}`}
      role="img"
      aria-label="CadenceGuard pipeline: mechanical, water-quality, rainfall and repair-log sources flow into the fusion pipeline, then the ML engine, then the dashboard."
    >
      <defs>
        <clipPath id="hx-tank-clip">
          <rect x="172" y="266" width="216" height="114" rx="20" />
        </clipPath>
      </defs>

      {/* pipe walls, then bores, so every joint reads as one casting */}
      <g fill="none" strokeLinejoin="round">
        {PIPES.map((p) => (
          <path key={p.key} d={p.d} stroke="var(--ink)" strokeWidth="20" />
        ))}
        {PIPES.map((p) => (
          <path key={p.key} d={p.d} stroke="#fff" strokeWidth="16" />
        ))}
      </g>

      {/* water: droplets carried along each bore */}
      <g fill="none" strokeLinecap="round">
        {INLETS.map((p) => (
          <path key={p.key} d={p.d} className={`hx-flow hx-flow--${p.key}`} />
        ))}
        {TRUNK.map((p) => (
          <path key={p.key} d={p.d} className="hx-flow hx-flow--trunk" />
        ))}
      </g>

      {/* the cadence: a slug of water that beats through the system */}
      <g fill="none" strokeLinecap="round">
        {INLETS.map((p) => (
          <path key={p.key} d={p.d} pathLength="1" className="hx-pulse" />
        ))}
        {TRUNK.map((p) => (
          <path
            key={p.key}
            d={p.d}
            pathLength="1"
            className="hx-pulse"
            style={{ animationDelay: `${p.delay}s` }}
          />
        ))}
      </g>

      <g className="hx-hardware">
        {FLANGES.map(([x, y, w, h], i) => (
          <rect key={i} x={x} y={y} width={w} height={h} rx="2" />
        ))}
        {[140, 420].map((x, i) => (
          <g key={x}>
            <rect x={x - 2} y="170" width="4" height="16" />
            <circle cx={x} cy="157" r="14" />
            <path d={`M${x - 8} 161 A9 9 0 0 1 ${x + 8} 161`} fill="none" strokeWidth="1" />
            <line
              x1={x}
              y1="158"
              x2={x}
              y2="148"
              className="hx-needle"
              style={{ transformOrigin: `${x}px 158px`, animationDelay: `${i * -1.3}s` }}
            />
          </g>
        ))}
      </g>

      {/* sources */}
      {INLETS.map((p) => (
        <g
          key={p.key}
          className={`hx-node hx-inlet${p.context ? ' hx-inlet--context' : ''}`}
          aria-label={`${p.code} — ${p.label}`}
          onMouseEnter={() => setHover(p.key)}
          onMouseLeave={() => setHover(null)}
          onFocus={() => setHover(p.key)}
          onBlur={() => setHover(null)}
          {...activate(() => onSelect(p.select))}
        >
          <rect x={p.x - 56} y="4" width="112" height="54" rx="12" className="hx-box" />
          <text x={p.x} y="32" textAnchor="middle" className="hx-code">
            {p.code}
          </text>
          <text x={p.x} y="47" textAnchor="middle" className="hx-label">
            {p.label}
          </text>
        </g>
      ))}

      {/* B — the fusion tank */}
      <g className="hx-node hx-tank" aria-label="B — Fusion pipeline" {...activate(() => onSelect('b'))}>
        <rect x="170" y="264" width="220" height="118" rx="22" className="hx-frame" />
        <g clipPath="url(#hx-tank-clip)">
          <path d={wave(50, 318, 480, 60, 6)} className="hx-water hx-water--back" />
          <path d={wave(50, 316, 480, 60, 5)} className="hx-water" />
          {[
            [206, 3, 0],
            [252, 2.2, 1.1],
            [318, 3.4, 0.5],
            [356, 2.4, 1.7],
          ].map(([cx, r, delay]) => (
            <circle
              key={cx}
              cx={cx}
              cy="372"
              r={r}
              className="hx-bubble"
              style={{ animationDelay: `${delay}s` }}
            />
          ))}
        </g>
        <text x="190" y="295" className="hx-code">B</text>
        <text x="190" y="309" className="hx-label" textAnchor="start">Fusion</text>
        <text x="372" y="292" textAnchor="end" className="hx-read">
          WAI {readings.wai.toFixed(2)}
        </text>
        <text x="372" y="306" textAnchor="end" className="hx-read">
          PSI {readings.psi.toFixed(2)}
        </text>
      </g>

      {/* C — the ML engine, an impeller made of the CadenceGuard vanes */}
      <g className="hx-node" aria-label="C — ML engine" {...activate(() => onSelect('c'))}>
        <circle cx="280" cy="486" r="50" className="hx-frame" />
        <circle cx="280" cy="486" r="42" className="hx-ring" />
        <g transform="translate(238 444) scale(0.42)">
          <g className="hx-impeller">
            <circle cx="100" cy="100" r="100" fill="none" />
            {VANES.map((d) => (
              <path key={d} d={d} />
            ))}
          </g>
          <path d={DROP} className="hx-impeller-drop" />
        </g>
        <text x="344" y="452" className="hx-code">C</text>
        <text x="344" y="466" className="hx-label" textAnchor="start">ML engine</text>
      </g>

      {/* D — the output */}
      <g className="hx-node" aria-label="D — Dashboard output">
        <rect x="330" y="542" width="210" height="100" rx="14" className="hx-frame" />
        <text x="344" y="562" className="hx-label" textAnchor="start">D · Pump A1-014</text>
        <circle cx="489" cy="559" r="3.5" className="hx-blink" />
        <text x="528" y="562" textAnchor="end" className="hx-label hx-label--ink">Watch</text>
        <text x="344" y="602" className="hx-rul">
          18
          <tspan dx="6" className="hx-label hx-label--ink">days left</tspan>
        </text>
        <path
          d="M344 624 H398 l6 -10 l6 18 l6 -14 l4 6 H466 l5 -8 l5 12 l4 -4 H526"
          pathLength="1"
          className="hx-ecg"
        />
      </g>

      {/* where it all ends up: someone's tap */}
      <g className="hx-hardware">
        <rect x="66" y="546" width="28" height="12" rx="3" />
      </g>
      <path
        d="M80 562 C83.5 568 85 570.5 85 573 A5 5 0 0 1 75 573 C75 570.5 76.5 568 80 562 Z"
        className="hx-drip"
      />
      <ellipse cx="80" cy="630" rx="26" ry="5" className="hx-ripple" />
      <path d="M36 630 H124" className="hx-pool" />
      <text x="100" y="592" className="hx-label" textAnchor="start">Someone’s tap</text>
    </svg>
  )
}
