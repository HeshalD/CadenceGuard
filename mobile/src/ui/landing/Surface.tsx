import { useEffect, useRef, useState } from 'react'
import { Animated, Easing, View } from 'react-native'
import { Text } from '../Text'
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from 'react-native-svg'
import { F } from '../../lib/fonts'
import { phase, useClock } from './clock'

const INK = '#0b0b0b'

// Illustrative readings for the ticker, as on the website: not live data, and labelled as a sample.
const FEED: [string, string][] = [
  ['Vibration', '2.10 mm/s'],
  ['pH', '7.24'],
  ['Turbidity', '1.3 NTU'],
  ['TDS', '412 ppm'],
  ['Flow', '18.2 L/s'],
  ['Motor current', '3.42 A'],
  ['Bearing temp', '41.8 °C'],
  ['Rainfall · Badulla', '12 mm'],
  ['WAI', '0.42'],
  ['PSI', '0.31'],
  ['RUL · Pump A1-014', '18 days'],
]

function wave(width: number, wl: number, y: number, amp: number) {
  let d = `M0 ${y}`
  for (let x = 0; x < width; x += wl) d += ` q${wl / 4} ${-amp} ${wl / 2} 0 t${wl / 2} 0`
  return `${d} V80 H0 Z`
}

/** The water body at the foot of the hero, with the sample feed scrolling inside it. */
export function Surface({ width }: { width: number }) {
  const t = useClock()
  const FRONT = 140
  const BACK = 96
  const front = wave(width + FRONT * 2, FRONT, 34, 9)
  const back = wave(width + BACK * 2, BACK, 30, 8)

  const x = useRef(new Animated.Value(0)).current
  const [setWidth, setSetWidth] = useState(0)
  const [boxWidth, setBoxWidth] = useState(0)

  useEffect(() => {
    if (setWidth <= 0) return
    x.setValue(0)
    const run = Animated.loop(Animated.timing(x, { toValue: -setWidth, duration: (setWidth / 38) * 1000, easing: Easing.linear, useNativeDriver: true }))
    run.start()
    return () => run.stop()
  }, [setWidth, x])

  const items = (key: string) => (
    <View key={key} style={{ flexDirection: 'row' }}>
      {FEED.map(([k, v]) => (
        <Text key={k} style={{ paddingRight: 34, fontFamily: F.cond, fontSize: 13, letterSpacing: 1.5, color: 'rgba(255,255,255,0.6)' }}>
          {k.toUpperCase()} <Text style={{ fontFamily: F.sans, letterSpacing: 0.3, color: '#fff' }}>{v}</Text>
        </Text>
      ))}
    </View>
  )

  return (
    <View style={{ width, overflow: 'hidden' }}>
      <Svg width={width} height={56} viewBox={`0 0 ${width} 80`} preserveAspectRatio="none">
        <Path d={back} fill={INK} opacity={0.28} transform={`translate(${-BACK * (1 - phase(t, 4.5))} 0)`} />
        <Path d={front} fill={INK} transform={`translate(${-FRONT * phase(t, 3)} 0)`} />
      </Svg>
      <View style={{ marginTop: -1, backgroundColor: INK, paddingVertical: 14, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', gap: 14 }}>
        <View style={{ borderWidth: 1, borderColor: 'rgba(255,255,255,0.5)', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 4 }}>
          <Text style={{ color: '#fff', fontFamily: F.cond, fontSize: 11.5, letterSpacing: 2 }}>SAMPLE FEED</Text>
        </View>
        <View style={{ flex: 1, overflow: 'hidden' }} onLayout={(e) => setBoxWidth(e.nativeEvent.layout.width)}>
          <Animated.View style={{ flexDirection: 'row', width: 4000, transform: [{ translateX: x }] }}>
            <View onLayout={(e) => setSetWidth(e.nativeEvent.layout.width)}>{items('a')}</View>
            {items('b')}
            {items('c')}
          </Animated.View>
          {boxWidth > 0 && (
            <Svg width={boxWidth} height="100%" style={{ position: 'absolute', left: 0, top: 0 }} pointerEvents="none">
              <Defs>
                <LinearGradient id="fadeL" x1="0" y1="0" x2="1" y2="0">
                  <Stop offset="0" stopColor={INK} stopOpacity="1" />
                  <Stop offset="1" stopColor={INK} stopOpacity="0" />
                </LinearGradient>
                <LinearGradient id="fadeR" x1="0" y1="0" x2="1" y2="0">
                  <Stop offset="0" stopColor={INK} stopOpacity="0" />
                  <Stop offset="1" stopColor={INK} stopOpacity="1" />
                </LinearGradient>
              </Defs>
              <Rect x={0} y={0} width={22} height="100%" fill="url(#fadeL)" />
              <Rect x={boxWidth - 22} y={0} width={22} height="100%" fill="url(#fadeR)" />
            </Svg>
          )}
        </View>
      </View>
    </View>
  )
}
