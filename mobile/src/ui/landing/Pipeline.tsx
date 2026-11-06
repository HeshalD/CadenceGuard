import { memo } from 'react'
import Svg, { Circle, ClipPath, Defs, Ellipse, G, Line, Path, Rect, Text as SvgText } from 'react-native-svg'
import { F } from '../../lib/fonts'
import { kf, phase, useClock } from './clock'
import { pathLength } from './pathLength'

// The website's pipeline drawing, ported for the phone: four sources feed a manifold, drain into the fusion tank (B),
// get pumped by the ML engine (C), and come out at the dashboard (D) and at someone's tap. Every motion in the
// website's CSS is reproduced from the shared clock. Labels are larger than the website's because the drawing
// is shown at phone width.

const INK = '#0b0b0b'

const INLETS = [
  { key: 'a1', x: 70, code: 'A1', label: 'Mechanical', d: 'M70 58 V170 Q70 196 96 196 H280', context: false },
  { key: 'a2', x: 210, code: 'A2', label: 'Water quality', d: 'M210 58 V180 Q210 196 226 196 H280', context: false },
  { key: 'rain', x: 350, code: 'RAIN', label: 'Weather API', d: 'M350 58 V180 Q350 196 334 196 H280', context: true },
  { key: 'logs', x: 490, code: 'LOGS', label: 'NWSDB repairs', d: 'M490 58 V170 Q490 196 464 196 H280', context: true },
]

const TRUNK = [
  { key: 'drop', d: 'M280 196 V264', delay: 1.0 },
  { key: 'tc', d: 'M280 382 V436', delay: 1.9 },
  { key: 'cd', d: 'M330 486 H404 Q434 486 434 516 V542', delay: 2.5 },
  { key: 'tap', d: 'M230 486 H108 Q80 486 80 514 V548', delay: 2.5 },
]

const PIPES = [...INLETS.map((p) => ({ ...p, delay: 0 })), ...TRUNK].map((p) => ({ ...p, len: pathLength(p.d) }))

const FLANGES: [number, number, number, number][] = [
  ...INLETS.map(({ x }): [number, number, number, number] => [x - 13, 114, 26, 8]),
  [267, 226, 26, 8],
  [267, 405, 26, 8],
  [366, 473, 8, 26],
  [156, 473, 8, 26],
]

const VANES = [
  'M100.0,66.0 L90.0,59.4 L76.0,54.6 L62.9,52.9 L47.4,53.8',
  'M132.3,89.5 L135.5,77.9 L135.8,63.2 L133.3,50.1 L127.7,35.7',
  'M120.0,127.5 L132.0,126.9 L146.1,122.7 L157.7,116.3 L169.7,106.5',
  'M80.0,127.5 L84.3,138.7 L92.7,150.8 L102.4,159.9 L115.4,168.3',
  'M67.7,89.5 L58.3,97.0 L49.4,108.8 L43.7,120.8 L39.8,135.7',
]
const DROP = 'M100,74.5 C108.2,88 115,95.5 115,103 A15,15 0 0 1 85,103 C85,95.5 91.8,88 100,74.5 Z'
const TAP_DROP = 'M80,562 C83.5,568 85,570.5 85,573 A5,5 0 0 1 75,573 C75,570.5 76.5,568 80,562 Z'
const ECG = 'M344 624 L398 624 L404 614 L410 632 L416 618 L420 624 L466 624 L471 616 L476 628 L480 624 L526 624'
const ECG_LEN = pathLength(ECG)

function wave(x0: number, y: number, len: number, wl = 60, amp = 5) {
  let d = `M${x0} ${y}`
  for (let x = 0; x < len; x += wl) d += ` q${wl / 4} ${-amp} ${wl / 2} 0 t${wl / 2} 0`
  return `${d} V${y + 140} H${x0} Z`
}
const WAVE_FRONT = wave(50, 316, 480, 60, 5)
const WAVE_BACK = wave(50, 318, 480, 60, 6)

export interface PipelineInfo {
  alerts: number
  pumps: number
  state: 'ok' | 'watch' | 'act'
  pumpName: string
}

/** Where a tap on a part of the drawing should go. */
export type PipelineTarget = 'mechanical' | 'water' | 'fusion' | 'engine' | 'output'

const up = (s: string) => s.toUpperCase()

// Parts that never move are drawn once; React skips them on every animation tick.
const Walls = memo(function Walls() {
  return (
    <G fill="none" strokeLinejoin="round">
      {PIPES.map((p) => (
        <Path key={`w${p.key}`} d={p.d} stroke={INK} strokeWidth={20} />
      ))}
      {PIPES.map((p) => (
        <Path key={`b${p.key}`} d={p.d} stroke="#fff" strokeWidth={16} />
      ))}
    </G>
  )
})

const Flanges = memo(function Flanges() {
  return (
    <G fill="#fff" stroke={INK} strokeWidth={2}>
      {FLANGES.map(([x, y, w, h], i) => (
        <Rect key={i} x={x} y={y} width={w} height={h} rx={2} />
      ))}
    </G>
  )
})

export function Pipeline({ width, info, onSelect }: { width: number; info: PipelineInfo; onSelect: (t: PipelineTarget) => void }) {
  const t = useClock()
  const stateText = info.state === 'act' ? 'Act now' : info.state === 'watch' ? 'Watch' : 'Healthy'
  const numX = 344 + String(info.alerts).length * 19 + 8

  // drip: falls from the tap, then ripples in the pool below
  const dp = phase(t, 2)
  const dripY = dp < 0.22 ? kf(dp, [[0, -4], [0.22, 0]]) : dp < 0.6 ? kf(dp, [[0.22, 0], [0.6, 54]], (x) => x * x) : 54
  const dripS = dp < 0.22 ? kf(dp, [[0, 0.3], [0.22, 1]]) : 1
  const dripO = dp < 0.22 ? kf(dp, [[0, 0], [0.22, 1]]) : dp < 0.6 ? 1 : 0
  const rp = phase(t, 2)
  const rippleS = rp < 0.6 ? 0.1 : 0.1 + 0.9 * (1 - (1 - (rp - 0.6) / 0.4) ** 2)
  const rippleO = rp < 0.6 ? 0 : rp < 0.62 ? (rp - 0.6) / 0.02 : 1 - (rp - 0.62) / 0.38

  // heartbeat of the drop in the impeller
  const bp = phase(t, 4)
  const beat = kf(bp, [[0, 1], [0.7, 1], [0.77, 0.76], [0.85, 1.08], [1, 1]])

  return (
    <Svg width={width} height={(width * 650) / 560} viewBox="0 0 560 650">
      <Defs>
        <ClipPath id="hx-tank-clip">
          <Rect x={172} y={266} width={216} height={114} rx={20} />
        </ClipPath>
      </Defs>

      {/* pipe walls, then bores, so every joint reads as one casting */}
      <Walls />

      {/* water: droplets carried along each bore */}
      <G fill="none" strokeLinecap="round">
        {PIPES.map((p) => (
          <Path key={`f${p.key}`} d={p.d} stroke={INK} strokeWidth={4} strokeDasharray="0.5 13.5" strokeDashoffset={-14 * phase(t, 0.7)} />
        ))}
      </G>

      {/* the cadence: a slug of water that beats through the system */}
      <G fill="none">
        {PIPES.map((p) => {
          const lt = (t - p.delay) / 4
          const local = lt < 0 ? 0 : lt - Math.floor(lt)
          const off = lt < 0 ? 0.2 : kf(local, [[0, 0.2], [0.28, -1.1], [1, -1.1]])
          return (
            <Path
              key={`p${p.key}`}
              d={p.d}
              stroke={INK}
              strokeWidth={10}
              strokeDasharray={`${0.07 * p.len} ${1.5 * p.len}`}
              strokeDashoffset={off * p.len}
            />
          )
        })}
      </G>

      {/* hardware: flanges and two pressure gauges */}
      <Flanges />
      <G fill="#fff" stroke={INK} strokeWidth={2}>
        {[140, 420].map((x, i) => {
          const a = kf(phase(t, 2.6, i * -1.3), [[0, -50], [0.55, 42], [0.7, 26], [1, -50]])
          return (
            <G key={x}>
              <Rect x={x - 2} y={170} width={4} height={16} />
              <Circle cx={x} cy={157} r={14} />
              <Path d={`M${x - 8} 161 A9 9 0 0 1 ${x + 8} 161`} fill="none" strokeWidth={1} />
              <Line x1={x} y1={158} x2={x} y2={148} strokeWidth={2} strokeLinecap="round" transform={`rotate(${a} ${x} 158)`} />
            </G>
          )
        })}
      </G>

      {/* sources */}
      {INLETS.map((p) => (
        <G key={p.key} onPress={() => onSelect(p.key === 'a1' ? 'mechanical' : 'water')}>
          <Rect x={p.x - 56} y={4} width={112} height={54} rx={12} fill="#fff" stroke={INK} strokeWidth={2.5} strokeDasharray={p.context ? '5 4' : undefined} />
          <SvgText x={p.x} y={31} textAnchor="middle" fontFamily={F.it} fontSize={24} fill={INK}>
            {p.code}
          </SvgText>
          <SvgText x={p.x} y={49} textAnchor="middle" fontFamily={F.cond} fontSize={12.5} letterSpacing={1} fill="#6a6a68">
            {up(p.label)}
          </SvgText>
        </G>
      ))}

      {/* B: the fusion tank */}
      <G onPress={() => onSelect('fusion')}>
        <Rect x={170} y={264} width={220} height={118} rx={22} fill="#fff" stroke={INK} strokeWidth={2.5} />
        <G clipPath="url(#hx-tank-clip)">
          <Path d={WAVE_BACK} fill="#e4e4e1" transform={`translate(${-60 * (1 - phase(t, 4.4))} 0)`} />
          <Path d={WAVE_FRONT} fill="#f4f4f2" stroke={INK} strokeWidth={1.5} transform={`translate(${-60 * phase(t, 3)} 0)`} />
          {(
            [
              [206, 3, 0],
              [252, 2.2, 1.1],
              [318, 3.4, 0.5],
              [356, 2.4, 1.7],
            ] as const
          ).map(([cx, r, delay]) => {
            const lt = (t - delay) / 2.4
            const p = lt < 0 ? 0 : lt - Math.floor(lt)
            const o = lt < 0 ? 0 : kf(p, [[0, 0], [0.15, 1], [1, 0]], (x) => x)
            return <Circle key={cx} cx={cx} cy={372 - 48 * (lt < 0 ? 0 : p * p)} r={r} fill="#fff" stroke={INK} strokeWidth={1.2} opacity={o} />
          })}
        </G>
        <SvgText x={190} y={296} fontFamily={F.it} fontSize={24} fill={INK}>
          B
        </SvgText>
        <SvgText x={190} y={311} fontFamily={F.cond} fontSize={12} letterSpacing={1.2} fill="#6a6a68">
          FUSION
        </SvgText>
        <SvgText x={372} y={292} textAnchor="end" fontFamily={F.cond} fontSize={13.5} letterSpacing={1} fill={INK}>
          {`ALERTS ${info.alerts}`}
        </SvgText>
        <SvgText x={372} y={308} textAnchor="end" fontFamily={F.cond} fontSize={13.5} letterSpacing={1} fill={INK}>
          {`PUMPS ${info.pumps}`}
        </SvgText>
      </G>

      {/* C: the ML engine, an impeller made of the CadenceGuard vanes */}
      <G onPress={() => onSelect('engine')}>
        <Circle cx={280} cy={486} r={50} fill="#fff" stroke={INK} strokeWidth={2.5} />
        <Circle cx={280} cy={486} r={42} fill="none" stroke={INK} strokeWidth={1} strokeDasharray="2 5" transform={`rotate(${360 * phase(t, 24)} 280 486)`} />
        <G transform="translate(238 444) scale(0.42)">
          <G fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" transform={`rotate(${-360 * phase(t, 2.6)} 100 100)`}>
            {VANES.map((d) => (
              <Path key={d} d={d} />
            ))}
          </G>
          <Path d={DROP} fill="none" stroke={INK} strokeWidth={6} transform={`translate(100 96) scale(${beat}) translate(-100 -96)`} />
        </G>
        <SvgText x={344} y={454} fontFamily={F.it} fontSize={24} fill={INK}>
          C
        </SvgText>
        <SvgText x={344} y={470} fontFamily={F.cond} fontSize={12} letterSpacing={1.2} fill="#6a6a68">
          ML ENGINE
        </SvgText>
      </G>

      {/* D: the output */}
      <G onPress={() => onSelect('output')}>
        <Rect x={330} y={542} width={210} height={100} rx={14} fill="#fff" stroke={INK} strokeWidth={2.5} />
        <SvgText x={344} y={563} fontFamily={F.cond} fontSize={12} letterSpacing={1.1} fill="#6a6a68">
          {up(`D · ${info.pumpName}`.slice(0, 15))}
        </SvgText>
        <Circle cx={478} cy={559} r={3.5} fill={INK} opacity={kf(phase(t, 1.2), [[0, 1], [0.5, 0.15], [1, 1]])} />
        <SvgText x={528} y={563} textAnchor="end" fontFamily={F.cond} fontSize={12} letterSpacing={1.1} fill={INK}>
          {up(stateText)}
        </SvgText>
        <SvgText x={344} y={604} fontFamily={F.it} fontSize={34} fill={INK}>
          {String(info.alerts)}
        </SvgText>
        <SvgText x={numX} y={604} fontFamily={F.cond} fontSize={12} letterSpacing={1.1} fill={INK}>
          OPEN ALERTS
        </SvgText>
        <Path
          d={ECG}
          fill="none"
          stroke={INK}
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeDasharray={`${ECG_LEN} ${ECG_LEN}`}
          strokeDashoffset={ECG_LEN * (1 - 2 * phase(t, 4))}
        />
      </G>

      {/* where it all ends up: someone's tap */}
      <G fill="#fff" stroke={INK} strokeWidth={2}>
        <Rect x={66} y={546} width={28} height={12} rx={3} />
      </G>
      <Path
        d={TAP_DROP}
        fill="#fff"
        stroke={INK}
        strokeWidth={2}
        opacity={dripO}
        transform={`translate(80 562) translate(0 ${dripY}) scale(${dripS}) translate(-80 -562)`}
      />
      <Ellipse cx={80} cy={630} rx={26} ry={5} fill="none" stroke={INK} strokeWidth={1.5} opacity={rippleO} transform={`translate(80 630) scale(${rippleS}) translate(-80 -630)`} />
      <Path d="M36 630 H124" stroke={INK} strokeWidth={1.5} strokeLinecap="round" />
      <SvgText x={100} y={594} fontFamily={F.cond} fontSize={12} letterSpacing={1.1} fill="#6a6a68">
        {"SOMEONE'S TAP"}
      </SvgText>
    </Svg>
  )
}

