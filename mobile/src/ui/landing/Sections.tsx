import { useEffect, useRef } from 'react'
import { Animated, Easing, Pressable, View, type ViewStyle } from 'react-native'
import { Text } from '../Text'
import Svg, { Circle, G, Line, Path } from 'react-native-svg'
import { F } from '../../lib/fonts'
import { COMPONENTS } from '../../lib/landingData'
import { WaterWord } from './WaterWord'

// The rest of the website's landing page, written for a phone: the problem, the four components, the architecture,
// the dashboard, the impact and the team. Text is the website's own. Motion is limited to cheap native animations
// so scrolling stays smooth.

const INK = '#0b0b0b'
const MUTE = '#5c5c5a'
const RULE = 'rgba(11,11,11,0.14)'

export function Eyebrow({ children }: { children: string }) {
  return <Text style={{ fontFamily: F.cond, fontSize: 13, letterSpacing: 2.6, color: MUTE }}>{children.toUpperCase()}</Text>
}

function Title({ children }: { children: string }) {
  return <Text style={{ fontFamily: F.it, fontSize: 36, lineHeight: 46, color: INK }}>{children}</Text>
}

function Body({ children, style }: { children: string; style?: object }) {
  return <Text style={[{ fontFamily: F.sans, fontSize: 16, lineHeight: 24, color: '#2b2b2a' }, style]}>{children}</Text>
}

function Tag({ children }: { children: string }) {
  return (
    <View style={{ alignSelf: 'flex-start', borderWidth: 1.5, borderColor: INK, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 3 }}>
      <Text style={{ fontFamily: F.cond, fontSize: 11.5, letterSpacing: 1.6, color: INK }}>{children.toUpperCase()}</Text>
    </View>
  )
}

export function Head({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <View style={{ gap: 10 }}>
      <Eyebrow>{eyebrow}</Eyebrow>
      <Title>{title}</Title>
      {sub ? <Body style={{ color: MUTE }}>{sub}</Body> : null}
    </View>
  )
}

/** Droplets carried along a line, like water in a pipe. Runs on the native thread. */
function Flow({ length, vertical, style }: { length: number; vertical?: boolean; style?: ViewStyle }) {
  const v = useRef(new Animated.Value(0)).current
  useEffect(() => {
    const run = Animated.loop(Animated.timing(v, { toValue: 1, duration: 700, easing: Easing.linear, useNativeDriver: true }))
    run.start()
    return () => run.stop()
  }, [v])
  const move = v.interpolate({ inputRange: [0, 1], outputRange: [0, 14] })
  return (
    <View style={[{ overflow: 'hidden', width: vertical ? 6 : length, height: vertical ? length : 6 }, style]}>
      <Animated.View style={{ transform: [vertical ? { translateY: move } : { translateX: move }] }}>
        <Svg width={vertical ? 6 : length + 14} height={vertical ? length + 14 : 6}>
          <Line
            x1={vertical ? 3 : 0}
            y1={vertical ? -14 : 3}
            x2={vertical ? 3 : length + 14}
            y2={vertical ? length : 3}
            stroke={INK}
            strokeWidth={4}
            strokeLinecap="round"
            strokeDasharray="0.5 13.5"
          />
        </Svg>
      </Animated.View>
    </View>
  )
}

/** Fades gently in and out, for icons that should feel alive without costing anything. */
function Breathe({ children, delay = 0 }: { children: React.ReactNode; delay?: number }) {
  const v = useRef(new Animated.Value(0)).current
  useEffect(() => {
    const run = Animated.sequence([
      Animated.delay(delay),
      Animated.loop(
        Animated.sequence([
          Animated.timing(v, { toValue: 1, duration: 1100, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
          Animated.timing(v, { toValue: 0, duration: 1100, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        ]),
      ),
    ])
    run.start()
    return () => run.stop()
  }, [v, delay])
  return <Animated.View style={{ opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.55, 1] }) }}>{children}</Animated.View>
}

// ---------------------------------------------------------------- 01 The problem

const TIMELINE = [
  ['Today', 'Pumps are inspected by ear or by hand.'],
  ['Too late', 'A fault is caught only after it’s already audible or visible.'],
  ['Too costly', 'By then the cheap fix is gone — only the expensive one remains.'],
]

const COST = [
  {
    who: 'NWSDB & engineers',
    items: [
      'Faults are diagnosed reactively — only after damage is done.',
      'Emergency repairs strain budgets meant for planned maintenance.',
      'Decades of tacit knowledge walk out the door when experienced staff retire.',
      'No tool today to act before a pump fails — only after.',
    ],
  },
  {
    who: 'Communities & society',
    items: [
      'Supply disruption hits households, schools, hospitals and industry.',
      'Repeated outages erode public trust in essential services.',
      'Emergency-repair costs are ultimately passed on to the public.',
      'Every unplanned outage is a step back from SDG 6, 9 and 11.',
    ],
  },
]

const GEAR_TEETH = Array.from({ length: 8 }, (_, i) => {
  const a = (i * Math.PI) / 4
  const p = (r: number) => `${(28 + Math.cos(a) * r).toFixed(1)} ${(28 + Math.sin(a) * r).toFixed(1)}`
  return `M${p(14)} L${p(20)}`
}).join(' ')

function CauseIcon({ kind }: { kind: 'rain' | 'chem' | 'metal' }) {
  return (
    <Svg width={56} height={56} viewBox="0 0 56 56" fill="none" stroke={INK} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      {kind === 'rain' && <Path d="M18 6 l-5 12 M32 2 l-5 12 M46 6 l-5 12 M24 26 l-5 12 M38 26 l-5 12 M30 44 l-4 9" />}
      {kind === 'chem' && (
        <G>
          <Path d="M28 6 C36 18 42 24 42 32 A14 14 0 0 1 14 32 C14 24 20 18 28 6 Z" />
          <Circle cx={24} cy={34} r={2.4} />
          <Circle cx={31} cy={28} r={1.8} />
          <Circle cx={32} cy={38} r={1.4} />
        </G>
      )}
      {kind === 'metal' && (
        <G>
          <Circle cx={28} cy={28} r={14} />
          <Circle cx={28} cy={28} r={5} />
          <Path d={GEAR_TEETH} />
          <Path d="M36 16 l-4 7 l5 3 l-4 7" />
        </G>
      )}
    </Svg>
  )
}

export function Problem() {
  return (
    <View style={{ gap: 30 }}>
      <Head eyebrow="01 — The problem" title="“A fault only speaks when it’s already too loud.”" />

      <View style={{ gap: 0 }}>
        {TIMELINE.map(([tag, text], i) => (
          <View key={tag} style={{ flexDirection: 'row', gap: 14 }}>
            <View style={{ alignItems: 'center', width: 18 }}>
              <View style={{ width: 14, height: 14, borderRadius: 7, borderWidth: 2.5, borderColor: INK, backgroundColor: i === 2 ? INK : '#fff' }} />
              {i < TIMELINE.length - 1 ? <View style={{ flex: 1, width: 2, backgroundColor: INK, marginVertical: 2 }} /> : null}
            </View>
            <View style={{ flex: 1, gap: 6, paddingBottom: 22 }}>
              <Tag>{tag}</Tag>
              <Body>{text}</Body>
            </View>
          </View>
        ))}
      </View>

      <View style={{ gap: 14 }}>
        <Eyebrow>The invisible cause</Eyebrow>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          {(
            [
              ['rain', 'Rain falls'],
              ['chem', 'Chemistry shifts'],
              ['metal', 'Metal pays for it'],
            ] as const
          ).map(([k, label], i) => (
            <View key={k} style={{ flex: 1, alignItems: 'center', gap: 8 }}>
              <Breathe delay={i * 350}>
                <CauseIcon kind={k} />
              </Breathe>
              <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: INK, textAlign: 'center' }}>{label.toUpperCase()}</Text>
            </View>
          ))}
        </View>
        <Body>
          Rainfall changes the water. The water changes the chemistry. The chemistry wears the metal — slowly, invisibly, long before anyone can hear it.
        </Body>
      </View>

      <View style={{ gap: 8 }}>
        <Text style={{ fontFamily: F.it, fontSize: 24, lineHeight: 30, color: INK }}>
          This causal chain has never been measured for Sri Lankan water infrastructure.
        </Text>
        <Body>That gap has a name —</Body>
        <WaterWord text="CadenceGuard." size={42} />
      </View>

      <View style={{ gap: 14 }}>
        <Eyebrow>The cost of waiting · who feels it</Eyebrow>
        {COST.map(({ who, items }) => (
          <View key={who} style={{ borderWidth: 2, borderColor: INK, borderRadius: 18, backgroundColor: '#fff', padding: 16, gap: 10 }}>
            <Text style={{ fontFamily: F.it, fontSize: 24, color: INK }}>{who}</Text>
            {items.map((t) => (
              <View key={t} style={{ flexDirection: 'row', gap: 10 }}>
                <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: INK, marginTop: 9 }} />
                <Text style={{ flex: 1, fontFamily: F.sans, fontSize: 15, lineHeight: 22, color: '#2b2b2a' }}>{t}</Text>
              </View>
            ))}
          </View>
        ))}
        <Text style={{ fontFamily: F.it, fontSize: 22, lineHeight: 29, color: INK, borderLeftWidth: 3, borderLeftColor: INK, paddingLeft: 14 }}>
          “A pump failure isn’t just a maintenance ticket — it’s someone’s tap running dry.”
        </Text>
      </View>
    </View>
  )
}

// ---------------------------------------------------------------- 02 The four components

const initials = (name: string) =>
  name
    .split(' ')
    .slice(0, 2)
    .map((w) => w[0])
    .join('')

export function Components({ active, onChange, width }: { active: string; onChange: (id: string) => void; width: number }) {
  const c = COMPONENTS.find((x) => x.id === active) ?? COMPONENTS[0]
  const fade = useRef(new Animated.Value(1)).current
  const first = useRef(true)

  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    fade.setValue(0)
    Animated.timing(fade, { toValue: 1, duration: 450, easing: Easing.bezier(0.2, 0.7, 0.2, 1), useNativeDriver: true }).start()
  }, [active, fade])

  return (
    <View style={{ gap: 26 }}>
      <Head
        eyebrow="02 — The solution"
        title="Four components. One rhythm."
        sub="One warning — before it breaks. Open a valve to see what flows through each part of the system."
      />

      {/* the valves: a pipe with four taps, one open */}
      <View style={{ height: 112 }}>
        <View style={{ position: 'absolute', left: 0, top: 68, width }}>
          <View style={{ position: 'absolute', height: 14, width, top: -4, borderWidth: 2, borderColor: INK, borderRadius: 7, backgroundColor: '#fff' }} />
          <Flow length={width} style={{ marginTop: 0 }} />
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
          {COMPONENTS.map((item) => {
            const on = item.id === active
            return (
              <Pressable key={item.id} onPress={() => onChange(item.id)} accessibilityRole="tab" accessibilityState={{ selected: on }} style={{ width: width / 4, alignItems: 'center' }}>
                <View style={{ width: 28, height: 6, borderRadius: 3, backgroundColor: INK, transform: [{ rotate: on ? '0deg' : '-18deg' }], marginBottom: 6, marginTop: 6 }} />
                <View
                  style={{
                    width: 52,
                    height: 44,
                    borderRadius: 12,
                    borderWidth: 2.5,
                    borderColor: INK,
                    backgroundColor: on ? INK : '#fff',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Text style={{ fontFamily: F.it, fontSize: 22, color: on ? '#fff' : INK }}>{item.code}</Text>
                </View>
                <View style={{ height: 24 }} />
                <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.4, color: on ? INK : MUTE, textAlign: 'center' }}>{item.short.toUpperCase()}</Text>
              </Pressable>
            )
          })}
        </View>
      </View>

      <Animated.View style={{ gap: 22, opacity: fade, transform: [{ translateY: fade.interpolate({ inputRange: [0, 1], outputRange: [16, 0] }) }] }}>
        <View style={{ gap: 10 }}>
          <Eyebrow>{`Component ${c.code}`}</Eyebrow>
          <Text style={{ fontFamily: F.it, fontSize: 30, lineHeight: 38, color: INK }}>{c.title}</Text>
          <Text style={{ fontFamily: F.sans, fontSize: 17, lineHeight: 25, color: '#2b2b2a' }}>{c.tagline}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 4 }}>
            <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: INK, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ fontFamily: F.it, fontSize: 17, color: '#fff' }}>{initials(c.owner)}</Text>
            </View>
            <View>
              <Text style={{ fontFamily: F.sans, fontSize: 16, color: INK }}>{c.owner}</Text>
              <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>{c.ownerId}</Text>
            </View>
          </View>
          <View style={{ borderWidth: 2, borderColor: INK, borderRadius: 16, padding: 14, backgroundColor: '#fff', flexDirection: 'row', alignItems: 'baseline', gap: 12 }}>
            <Text style={{ fontFamily: F.it, fontSize: 34, color: INK }}>{c.metric[0]}</Text>
            <Text style={{ flex: 1, fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>{c.metric[1].toUpperCase()}</Text>
          </View>
        </View>

        <View style={{ gap: 8 }}>
          <Eyebrow>Research question</Eyebrow>
          <Text style={{ fontFamily: F.it, fontSize: 21, lineHeight: 28, color: INK, borderLeftWidth: 3, borderLeftColor: INK, paddingLeft: 14 }}>{c.question}</Text>
          <Body style={{ color: MUTE }}>{c.context}</Body>
        </View>

        <View style={{ gap: 8 }}>
          <Eyebrow>{c.signalsLabel}</Eyebrow>
          {c.signals.map(([name, desc], i) => (
            <View key={name} style={{ flexDirection: 'row', gap: 12, borderTopWidth: 1, borderTopColor: RULE, paddingTop: 10 }}>
              <Text style={{ fontFamily: F.it, fontSize: 18, color: MUTE, width: 28 }}>{`0${i + 1}`}</Text>
              <View style={{ flex: 1 }}>
                <Text style={{ fontFamily: F.sans, fontSize: 16, color: INK }}>{name}</Text>
                <Text style={{ fontFamily: F.sans, fontSize: 14, lineHeight: 20, color: MUTE }}>{desc}</Text>
              </View>
            </View>
          ))}
        </View>

        <View style={{ gap: 10 }}>
          <Eyebrow>{c.stepsLabel}</Eyebrow>
          {c.steps.map(([tag, name, desc]) => (
            <View key={tag} style={{ gap: 4, borderWidth: 1.5, borderColor: INK, borderRadius: 14, padding: 14, backgroundColor: '#fff' }}>
              <Tag>{tag}</Tag>
              <Text style={{ fontFamily: F.sans, fontSize: 17, color: INK }}>{name}</Text>
              <Text style={{ fontFamily: F.sans, fontSize: 14, lineHeight: 20, color: MUTE }}>{desc}</Text>
            </View>
          ))}
        </View>

        <View style={{ gap: 10 }}>
          <Eyebrow>What it adds</Eyebrow>
          {c.adds.map(([name, desc]) => (
            <View key={name} style={{ gap: 2, borderTopWidth: 1, borderTopColor: RULE, paddingTop: 10 }}>
              <Text style={{ fontFamily: F.sans, fontSize: 16, color: INK }}>{name}</Text>
              <Text style={{ fontFamily: F.sans, fontSize: 14, lineHeight: 20, color: MUTE }}>{desc}</Text>
            </View>
          ))}
        </View>
      </Animated.View>
    </View>
  )
}

// ---------------------------------------------------------------- 03 Architecture

export const LAYERS = [
  ['01', 'Edge sensing', 'A1 · A2', 'ESP32-S3 nodes at every pump — mechanical and water-quality — doing first-pass analysis on the device.'],
  ['02', 'Transport', 'MQTT', 'A broker decouples the edge nodes from processing and tolerates intermittent connectivity.'],
  ['03', 'Fusion', 'B', 'Streams are synchronised, joined with the Weather API and NWSDB repair logs, and engineered into WAI, PSI, lag and causal features.'],
  ['04', 'Storage', 'InfluxDB', 'Every reading and feature, time-aligned in a time-series database.'],
  ['05', 'Intelligence', 'C', 'LSTM anomaly detection, a water-conditioned RUL, and failure-mode classification — three model variants compared.'],
  ['→', 'Output', 'D', 'Pump health, RUL countdowns, maintenance recommendations, and SMS & email alerts.'],
] as const

export function ArchitectureHead() {
  return <Head eyebrow="03 — System architecture" title="One pipeline. Five layers." sub="Follow a single reading from the pump room to an engineer’s phone." />
}

/** One layer of the riser: a flange on a vertical pipe with water running down it. */
export function ArchitectureLayer({ layer, last }: { layer: (typeof LAYERS)[number]; last: boolean }) {
  const [n, name, tag, desc] = layer
  return (
    <View style={{ flexDirection: 'row', gap: 16 }}>
      <View style={{ alignItems: 'center', width: 44 }}>
        <View style={{ width: 44, height: 44, borderRadius: 12, borderWidth: 2.5, borderColor: INK, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ fontFamily: F.it, fontSize: 18, color: INK }}>{n}</Text>
        </View>
        {last ? null : (
          <View style={{ flex: 1, width: 14, borderLeftWidth: 2, borderRightWidth: 2, borderColor: INK, backgroundColor: '#fff', alignItems: 'center', minHeight: 40 }}>
            <Flow length={60} vertical style={{ flex: 1, height: undefined, width: 6 }} />
          </View>
        )}
      </View>
      <View style={{ flex: 1, gap: 6, paddingBottom: last ? 0 : 26 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <Text style={{ fontFamily: F.it, fontSize: 26, color: INK }}>{name}</Text>
          <Tag>{tag}</Tag>
        </View>
        <Body style={{ fontSize: 15, lineHeight: 22 }}>{desc}</Body>
      </View>
    </View>
  )
}

// ---------------------------------------------------------------- 04 Dashboard

const FEATURES = [
  ['Real-time pump health', 'Every pump on one board, graded Normal, Watch, Warning or Critical.'],
  ['Conditioned RUL countdowns', 'Days remaining per pump — shortened when the water turns aggressive.'],
  ['Maintenance recommendations', 'The countdown becomes a schedule, so repairs are planned, not panicked.'],
  ['Email & SMS alerts', 'The right engineer hears about it, wherever they are.'],
]

export function Output({ width }: { width: number }) {
  const blink = useRef(new Animated.Value(0)).current
  useEffect(() => {
    const run = Animated.loop(
      Animated.sequence([
        Animated.timing(blink, { toValue: 1, duration: 600, useNativeDriver: true }),
        Animated.timing(blink, { toValue: 0, duration: 600, useNativeDriver: true }),
      ]),
    )
    run.start()
    return () => run.stop()
  }, [blink])
  const cardW = width - 36
  return (
    <View style={{ gap: 26 }}>
      <Head eyebrow="04 — Component D · Dashboard" title="From prediction to action." sub="Built for NWSDB maintenance engineers — the people who have to act on the warning." />

      <View style={{ borderWidth: 2, borderColor: INK, borderRadius: 20, backgroundColor: '#fff', padding: 18, gap: 10 }}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
          <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>D — OUTPUT · PUMP A1-014</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <Animated.View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: INK, opacity: blink.interpolate({ inputRange: [0, 1], outputRange: [1, 0.15] }) }} />
            <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: INK }}>LIVE</Text>
          </View>
        </View>
        <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>ESTIMATED LIFE REMAINING</Text>
        <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8 }}>
          <Text style={{ fontFamily: F.it, fontSize: 76, lineHeight: 96, color: INK }}>18</Text>
          <Text style={{ fontFamily: F.cond, fontSize: 14, letterSpacing: 2, color: INK }}>DAYS</Text>
        </View>
        <Svg width={cardW} height={48} viewBox="0 0 400 48" preserveAspectRatio="none">
          <Path
            d="M0 30 H90 l8 -16 l9 30 l8 -24 l6 10 H210 l7 -12 l7 20 l6 -8 H300 l8 -18 l9 32 l7 -22 l5 8 H400"
            fill="none"
            stroke={INK}
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </Svg>
        <View style={{ flexDirection: 'row', gap: 16 }}>
          <View style={{ flex: 1 }}>
            <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>LIKELY CAUSE</Text>
            <Text style={{ fontFamily: F.it, fontSize: 20, color: INK }}>Mechanical wear</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>RECOMMENDED</Text>
            <Text style={{ fontFamily: F.it, fontSize: 20, color: INK }}>Inspect bearing</Text>
          </View>
        </View>
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
          {['Normal', 'Watch', 'Warning', 'Critical'].map((s) => (
            <View key={s} style={{ borderWidth: 1.5, borderColor: INK, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 3, backgroundColor: s === 'Watch' ? INK : '#fff' }}>
              <Text style={{ fontFamily: F.cond, fontSize: 11.5, letterSpacing: 1.6, color: s === 'Watch' ? '#fff' : INK }}>{s.toUpperCase()}</Text>
            </View>
          ))}
        </View>
        <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.6, color: MUTE }}>ILLUSTRATIVE EXAMPLE</Text>
      </View>

      <View style={{ gap: 16 }}>
        {FEATURES.map(([name, desc], i) => (
          <View key={name} style={{ flexDirection: 'row', gap: 14, borderTopWidth: 1, borderTopColor: RULE, paddingTop: 14 }}>
            <Text style={{ fontFamily: F.it, fontSize: 22, color: MUTE, width: 34 }}>{`0${i + 1}`}</Text>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ fontFamily: F.it, fontSize: 22, color: INK }}>{name}</Text>
              <Text style={{ fontFamily: F.sans, fontSize: 15, lineHeight: 22, color: MUTE }}>{desc}</Text>
            </View>
          </View>
        ))}
        <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center', borderTopWidth: 1, borderTopColor: RULE, paddingTop: 14 }}>
          <Tag>API</Tag>
          <Text style={{ flex: 1, fontFamily: F.sans, fontSize: 15, lineHeight: 22, color: MUTE }}>A backend API serves Component C’s predictions straight to the dashboard.</Text>
        </View>
      </View>
    </View>
  )
}

// ---------------------------------------------------------------- 05 Impact

const STORY = [
  'We started with a heartbeat.',
  'CadenceGuard listens to it continuously, across four layers.',
  'So NWSDB hears the irregular beat weeks before a pump ever fails.',
  'And engineers find out exactly why — through the system itself.',
]

const SDGS = [
  ['6', 'Clean water', 'Reliable water service'],
  ['9', 'Infrastructure', 'Resilient infrastructure'],
  ['11', 'Communities', 'Reduced risk to community water supply'],
]

export function Impact({ width }: { width: number }) {
  return (
    <View style={{ gap: 28 }}>
      <View style={{ gap: 14 }}>
        <Eyebrow>05 — The impact</Eyebrow>
        {STORY.map((line) => (
          <Text key={line} style={{ fontFamily: F.it, fontSize: 30, lineHeight: 39, color: INK }}>
            {line}
          </Text>
        ))}
        <Svg width={width} height={50} viewBox="0 0 1200 80" preserveAspectRatio="none">
          <Path
            d="M0 50 H300 l14 -30 l14 54 l14 -40 l10 16 H620 l10 -20 l10 30 l8 -10 H860 l16 -44 l14 64 l12 -34 l8 14 H1200"
            fill="none"
            stroke={INK}
            strokeWidth={3}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </Svg>
      </View>
      <View style={{ gap: 12 }}>
        {SDGS.map(([n, short, long]) => (
          <View key={n} style={{ flexDirection: 'row', alignItems: 'center', gap: 16, borderWidth: 2, borderColor: INK, borderRadius: 18, backgroundColor: '#fff', padding: 14 }}>
            <View style={{ width: 64, height: 64, borderRadius: 14, backgroundColor: INK, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ fontFamily: F.cond, fontSize: 10, letterSpacing: 2, color: 'rgba(255,255,255,0.7)' }}>SDG</Text>
              <Text style={{ fontFamily: F.it, fontSize: 28, lineHeight: 36, color: '#fff' }}>{n}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={{ fontFamily: F.it, fontSize: 22, color: INK }}>{short}</Text>
              <Text style={{ fontFamily: F.sans, fontSize: 14, lineHeight: 20, color: MUTE }}>{long}</Text>
            </View>
          </View>
        ))}
      </View>
    </View>
  )
}

// ---------------------------------------------------------------- 06 Team

const SUPERVISORS = [
  ['Dr. Kapila Dissanayaka', 'Supervisor'],
  ['Mr. Amila Nuwan Alexander', 'Co-supervisor'],
]

const MEMBERS = [
  ['Sanjana P V A', 'IT23306554', 'c', 'C', 'Team leader · ML engine'],
  ['Dissanayake H.K', 'IT23289116', 'a1', 'A1', 'Mechanical sensing'],
  ['Perera H J A M', 'IT23309074', 'a2', 'A2', 'Water-quality sensing'],
  ['Masimbula M V P P', 'IT23188204', 'b', 'B', 'Data fusion'],
]

export function Team({ onSelect }: { onSelect: (id: string) => void }) {
  return (
    <View style={{ gap: 22 }}>
      <Head eyebrow="06 — The team" title="Four hands on one pipe." />
      <View style={{ gap: 12 }}>
        {SUPERVISORS.map(([name, role]) => (
          <View key={name} style={{ gap: 2, borderTopWidth: 1, borderTopColor: RULE, paddingTop: 10 }}>
            <Eyebrow>{role}</Eyebrow>
            <Text style={{ fontFamily: F.it, fontSize: 22, color: INK }}>{name}</Text>
          </View>
        ))}
      </View>
      <View style={{ gap: 12 }}>
        {MEMBERS.map(([name, id, key, code, role]) => (
          <Pressable
            key={id}
            onPress={() => onSelect(key)}
            accessibilityRole="button"
            style={({ pressed }) => ({
              flexDirection: 'row',
              alignItems: 'center',
              gap: 14,
              borderWidth: 2,
              borderColor: INK,
              borderRadius: 18,
              backgroundColor: '#fff',
              padding: 14,
              opacity: pressed ? 0.7 : 1,
            })}
          >
            <View style={{ width: 54, height: 54, borderRadius: 14, backgroundColor: INK, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ fontFamily: F.it, fontSize: 24, color: '#fff' }}>{code}</Text>
            </View>
            <View style={{ flex: 1, gap: 1 }}>
              <Text style={{ fontFamily: F.it, fontSize: 21, color: INK }}>{name}</Text>
              <Text style={{ fontFamily: F.sans, fontSize: 14, color: MUTE }}>{role}</Text>
              <Text style={{ fontFamily: F.cond, fontSize: 11.5, letterSpacing: 1.6, color: MUTE }}>{id}</Text>
            </View>
            <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.4, color: INK, textAlign: 'right', width: 62 }}>VIEW COMPONENT →</Text>
          </Pressable>
        ))}
      </View>
    </View>
  )
}
