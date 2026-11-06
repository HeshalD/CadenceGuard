import { useFonts } from 'expo-font'
import { useEffect, useRef, useState } from 'react'
import { Animated, Easing, StyleSheet, View } from 'react-native'
import { Text } from './Text'
import Svg, { G, Path } from 'react-native-svg'
import { FONT_FILES } from '../lib/fonts'
import { splashExit } from '../lib/splashState'
import { PlusBackground } from './components'

// The website's start-up splash: the logo spins while loading, the wordmark slides out beside it, then the whole
// thing fades up and the app shows. Timings match frontend/src/components/Splash.jsx.
const MIN_LOADING_MS = 2200
const REVEAL_MS = 3000
const EXIT_MS = 900
const LOGO = 120
const FONT = 'CoolveticaIt'

const ARCS = [
  'M38.7,28.7 A94,94 0 0 0 124.8,9.3',
  'M148.8,19.7 A94,94 0 0 0 193.9,95.6',
  'M191.5,121.6 A94,94 0 0 0 133.2,187.9',
  'M107.7,193.7 A94,94 0 0 0 26.6,158.8',
  'M13.3,136.3 A94,94 0 0 0 21.4,48.4',
]
const VANES = [
  'M100.0,66.0 L90.0,59.4 L76.0,54.6 L62.9,52.9 L47.4,53.8',
  'M132.3,89.5 L135.5,77.9 L135.8,63.2 L133.3,50.1 L127.7,35.7',
  'M120.0,127.5 L132.0,126.9 L146.1,122.7 L157.7,116.3 L169.7,106.5',
  'M80.0,127.5 L84.3,138.7 L92.7,150.8 L102.4,159.9 L115.4,168.3',
  'M67.7,89.5 L58.3,97.0 L49.4,108.8 L43.7,120.8 L39.8,135.7',
]
const DROP = 'M100,74.5 C108.2,88 115,95.5 115,103 A15,15 0 0 1 85,103 C85,95.5 91.8,88 100,74.5 Z'

/** One layer of the mark. The layers are separate so each can animate on its own, like the website. */
function Layer({ paths, style }: { paths: string[]; style?: object }) {
  return (
    <Animated.View style={[StyleSheet.absoluteFill, style]}>
      <Svg width={LOGO} height={LOGO} viewBox="0 0 200 200">
        <G fill="none" stroke="#000" strokeWidth={5.5} strokeLinecap="round" strokeLinejoin="round">
          {paths.map((d) => (
            <Path key={d} d={d} />
          ))}
        </G>
      </Svg>
    </Animated.View>
  )
}

function loop(value: Animated.Value, ms: number, easing: (t: number) => number, delay = 0) {
  value.setValue(0)
  const run = Animated.loop(Animated.timing(value, { toValue: 1, duration: ms, easing, useNativeDriver: true }))
  return Animated.sequence([Animated.delay(delay), run])
}

const SETTLE_MS = 500

/** The busy logo: arcs pulse in turn, the vanes step round, the drop breathes. When `running` turns false it
 * eases to rest (arcs fully drawn, vanes upright, drop full size) instead of freezing mid-motion. */
function SpinningLogo({ running }: { running: boolean }) {
  const arcs = useRef(ARCS.map(() => new Animated.Value(0))).current
  const vanes = useRef(new Animated.Value(0)).current
  const drop = useRef(new Animated.Value(0)).current

  useEffect(() => {
    if (!running) {
      const rest = (v: Animated.Value, to: number, ms: number) =>
        v.stopAnimation(() => Animated.timing(v, { toValue: to, duration: ms, easing: Easing.out(Easing.ease), useNativeDriver: true }).start())
      arcs.forEach((v) => rest(v, 0.35, SETTLE_MS))
      rest(drop, 0, SETTLE_MS)
      // The vanes repeat every 72 degrees, so finishing the current step lands exactly on the resting pose.
      vanes.stopAnimation((v) =>
        Animated.timing(vanes, { toValue: 1, duration: (1 - v) * 1100 + 150, easing: Easing.out(Easing.quad), useNativeDriver: true }).start(),
      )
      return
    }
    const all = Animated.parallel([
      ...arcs.map((v, i) => loop(v, 1450, Easing.bezier(0.3, 0, 0.5, 1), i * 100)),
      loop(vanes, 1100, Easing.linear),
      loop(drop, 1450, Easing.inOut(Easing.ease)),
    ])
    all.start()
    return () => all.stop()
  }, [running, arcs, vanes, drop])

  return (
    <View style={{ width: LOGO, height: LOGO }}>
      {ARCS.map((d, i) => (
        <Layer
          key={d}
          paths={[d]}
          style={{
            opacity: arcs[i].interpolate({ inputRange: [0, 0.35, 1], outputRange: [0.15, 1, 0.15] }),
            transform: [{ scale: arcs[i].interpolate({ inputRange: [0, 0.35, 1], outputRange: [0.93, 1, 1.05] }) }],
          }}
        />
      ))}
      <Layer
        paths={VANES}
        style={{ transform: [{ rotate: vanes.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '-72deg'] }) }] }}
      />
      <Layer
        paths={[DROP]}
        style={{ transform: [{ scale: drop.interpolate({ inputRange: [0, 0.5, 1], outputRange: [1, 0.87, 1] }) }] }}
      />
    </View>
  )
}

/** Covers the app while it starts. Mounted once in the root layout, so it plays when the app is opened from
 * closed (a new process) and not when it is merely brought back from the background. */
export function Splash({ onDone }: { onDone: () => void }) {
  const [fontsLoaded, fontError] = useFonts(FONT_FILES)
  const fontReady = fontsLoaded || !!fontError
  const [phase, setPhase] = useState<'loading' | 'settle' | 'reveal' | 'exit'>('loading')
  const [wordWidth, setWordWidth] = useState(0)
  const reveal = useRef(new Animated.Value(0)).current
  const exit = splashExit // shared, so the home screen can rise together with the logo
  const [minElapsed, setMinElapsed] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setMinElapsed(true), MIN_LOADING_MS)
    return () => clearTimeout(t)
  }, [])

  useEffect(() => {
    if (phase === 'loading' && minElapsed && fontReady && wordWidth > 0) setPhase('settle')
  }, [phase, minElapsed, fontReady, wordWidth])

  useEffect(() => {
    if (phase === 'settle') {
      // The logo stops spinning first; the wordmark only appears once it has come to rest.
      const t = setTimeout(() => setPhase('reveal'), SETTLE_MS + 250)
      return () => clearTimeout(t)
    }
    if (phase === 'reveal') {
      Animated.timing(reveal, { toValue: 1, duration: 2000, easing: Easing.bezier(0.45, 0, 0.25, 1), useNativeDriver: false }).start()
      const t = setTimeout(() => setPhase('exit'), REVEAL_MS)
      return () => clearTimeout(t)
    }
    if (phase === 'exit') {
      Animated.timing(exit, { toValue: 1, duration: EXIT_MS, easing: Easing.bezier(0.5, 0, 0.2, 1), useNativeDriver: true }).start()
      const t = setTimeout(onDone, EXIT_MS)
      return () => clearTimeout(t)
    }
  }, [phase, reveal, exit, onDone])

  const word = { fontFamily: fontReady ? FONT : undefined, fontSize: 40, color: '#000', paddingRight: 6 }

  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="auto">
      {/* The white plus background fades away as the logo rises, revealing the app underneath. */}
      <Animated.View style={[StyleSheet.absoluteFill, { opacity: exit.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }) }]}>
        <PlusBackground />
      </Animated.View>

      <Animated.View
        style={{
          ...StyleSheet.absoluteFill,
          alignItems: 'center',
          justifyContent: 'center',
          opacity: exit.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }),
          transform: [{ translateY: exit.interpolate({ inputRange: [0, 1], outputRange: [0, -240] }) }],
        }}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center' }}>
          <SpinningLogo running={phase === 'loading'} />
          <Animated.View
            style={{
              overflow: 'hidden',
              width: reveal.interpolate({ inputRange: [0, 1], outputRange: [0, wordWidth + 16] }),
              opacity: reveal,
              marginLeft: reveal.interpolate({ inputRange: [0, 1], outputRange: [0, 16] }),
            }}
          >
            <Text numberOfLines={1} style={[word, { width: wordWidth + 16 }]}>
              CadenceGuard
            </Text>
          </Animated.View>
        </View>
      </Animated.View>

      {/* Unseen copy of the wordmark, only to learn how wide it is in this font. */}
      <Text
        numberOfLines={1}
        style={[word, { position: 'absolute', opacity: 0 }]}
        onLayout={(e) => setWordWidth(Math.ceil(e.nativeEvent.layout.width))}
      >
        CadenceGuard
      </Text>
    </View>
  )
}
