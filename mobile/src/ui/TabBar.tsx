import type { BottomTabBarProps } from 'expo-router/build/layouts/Tabs'
import { useEffect, useRef } from 'react'
import { Animated, Easing, Pressable, useWindowDimensions, View } from 'react-native'
import { Text } from './Text'
import Svg, { Circle, G, Line, Path } from 'react-native-svg'
import { F } from '../lib/fonts'

// The bottom menu: a black bar whose active tab is a white circle ringed in black, like a bulb rising out of water.
// Switching tabs makes the bulb flow along the bar: it stretches as it travels, the bar's top edge keeps rolling
// like a wave, a swell runs along the top edge in the direction of travel and settles flat again, and the icon inside
// changes as it passes each tab. Nothing moves while you stay on a tab. All motion runs on the native thread.

const INK = '#0b0b0b'
const BAR = 62 // height of the black bar
const R = 34 // radius of the black ring
const RISE = 28 // how far the ring stands above the bar
const WHITE = 25 // radius of the white circle
const BULB_W = 108
const WAVE = 56 // wavelength of the rolling edge

type IconName = 'index' | 'alerts' | 'charts' | 'more'

/** Icons drawn in the website's style: thin rounded strokes and a water drop. */
function TabIcon({ name, color, size = 26 }: { name: IconName; color: string; size?: number }) {
  if (name === 'index')
    // the CadenceGuard mark
    return (
      <Svg width={size} height={size} viewBox="0 0 200 200">
        <G fill="none" stroke={color} strokeWidth={13} strokeLinecap="round" strokeLinejoin="round">
          <Path d="M38.7,28.7 A94,94 0 0 0 124.8,9.3" />
          <Path d="M148.8,19.7 A94,94 0 0 0 193.9,95.6" />
          <Path d="M191.5,121.6 A94,94 0 0 0 133.2,187.9" />
          <Path d="M107.7,193.7 A94,94 0 0 0 26.6,158.8" />
          <Path d="M13.3,136.3 A94,94 0 0 0 21.4,48.4" />
          <Path d="M100.0,66.0 L90.0,59.4 L76.0,54.6 L62.9,52.9 L47.4,53.8" />
          <Path d="M132.3,89.5 L135.5,77.9 L135.8,63.2 L133.3,50.1 L127.7,35.7" />
          <Path d="M120.0,127.5 L132.0,126.9 L146.1,122.7 L157.7,116.3 L169.7,106.5" />
          <Path d="M80.0,127.5 L84.3,138.7 L92.7,150.8 L102.4,159.9 L115.4,168.3" />
          <Path d="M67.7,89.5 L58.3,97.0 L49.4,108.8 L43.7,120.8 L39.8,135.7" />
          <Path d="M100,74.5 C108.2,88 115,95.5 115,103 A15,15 0 0 1 85,103 C85,95.5 91.8,88 100,74.5 Z" />
        </G>
      </Svg>
    )
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
      {name === 'alerts' && (
        <>
          {/* a bell with a water drop for a clapper */}
          <Path d="M12 2.8 V4.4" />
          <Path d="M5.4 16.8 H18.6 L17 14.8 V10.6 A5 5 0 0 0 7 10.6 V14.8 Z" />
          <Path d="M12 18.4 C13 19.6 13.5 20.1 13.5 20.7 A1.5 1.5 0 0 1 10.5 20.7 C10.5 20.1 11 19.6 12 18.4 Z" />
        </>
      )}
      {name === 'charts' && (
        <>
          {/* axes and a line that rolls like a wave */}
          <Path d="M3.5 3.5 V20.5 H20.5" />
          <Path d="M6.5 16 C8 9 9.8 9 11.2 13 C12.6 17 14.3 14 15.6 10 C16.5 7.4 17.8 7.6 19.2 6.4" />
          <Circle cx={19.2} cy={6.4} r={1.2} fill={color} />
        </>
      )}
      {name === 'more' && (
        <>
          {/* a gear */}
          <Circle cx={12} cy={12} r={5.2} />
          <Circle cx={12} cy={12} r={1.9} />
          <Line x1={12} y1={2.6} x2={12} y2={5.2} />
          <Line x1={12} y1={18.8} x2={12} y2={21.4} />
          <Line x1={2.6} y1={12} x2={5.2} y2={12} />
          <Line x1={18.8} y1={12} x2={21.4} y2={12} />
          <Line x1={5.4} y1={5.4} x2={7.2} y2={7.2} />
          <Line x1={16.8} y1={16.8} x2={18.6} y2={18.6} />
          <Line x1={5.4} y1={18.6} x2={7.2} y2={16.8} />
          <Line x1={16.8} y1={7.2} x2={18.6} y2={5.4} />
        </>
      )}
    </Svg>
  )
}

function waveEdge(width: number) {
  let d = 'M0 6'
  for (let x = 0; x < width; x += WAVE) d += ` q${WAVE / 4} -5 ${WAVE / 2} 0 t${WAVE / 2} 0`
  return `${d} V14 H0 Z`
}

export function TabBar({ state, descriptors, navigateToTab, insets }: BottomTabBarProps) {
  const { width } = useWindowDimensions()
  const n = state.routes.length
  const slot = width / n
  const pos = useRef(new Animated.Value(state.index)).current // fractional tab position of the bulb
  const flow = useRef(new Animated.Value(0)).current // 0 to 1 during a move: drives the stretch
  const dir = useRef(1) // which way the last move went: 1 to the right, -1 to the left
  const prev = useRef(state.index)

  useEffect(() => {
    if (prev.current === state.index) return
    dir.current = state.index > prev.current ? 1 : -1
    prev.current = state.index
    const ease = Easing.bezier(0.5, 0, 0.2, 1)
    flow.setValue(0)
    Animated.parallel([
      Animated.timing(pos, { toValue: state.index, duration: 620, easing: ease, useNativeDriver: true }),
      Animated.timing(flow, { toValue: 1, duration: 620, easing: Easing.linear, useNativeDriver: true }),
    ]).start()
  }, [state.index, pos, flow])

  // the swell runs the way the bulb is about to travel (the effect below records it once the move starts)
  const dirShift = () => (state.index > prev.current ? 1 : state.index < prev.current ? -1 : dir.current) * WAVE * 2
  const indices = state.routes.map((_, i) => i)
  const centers = indices.map((i) => i * slot + slot / 2)
  const bulbX = pos.interpolate({ inputRange: indices.length > 1 ? indices : [0, 1], outputRange: (indices.length > 1 ? centers : [centers[0], centers[0]]).map((c) => c - BULB_W / 2) })
  const near = (i: number) =>
    pos.interpolate({ inputRange: [i - 0.55, i, i + 0.55], outputRange: [0, 1, 0], extrapolate: 'clamp' })

  const total = BAR + insets.bottom

  return (
    <View style={{ height: total, backgroundColor: INK }}>
      {/* the swell along the top edge: flat at rest, it rises and runs with the bulb, then settles */}
      <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: -6, height: 14, overflow: 'hidden' }}>
        <Animated.View
          style={{
            width: width + WAVE * 6,
            marginLeft: -WAVE * 3,
            transform: [
              { translateY: flow.interpolate({ inputRange: [0, 0.3, 0.7, 1], outputRange: [-1, 0, 0, -1] }) },
              { scaleY: flow.interpolate({ inputRange: [0, 0.3, 0.7, 1], outputRange: [0.001, 1, 1, 0.001] }) },
              { translateX: flow.interpolate({ inputRange: [0, 1], outputRange: [0, dirShift()] }) },
            ],
          }}
        >
          <Svg width={width + WAVE * 6} height={14}>
            <Path d={waveEdge(width + WAVE * 6)} fill={INK} />
          </Svg>
        </Animated.View>
      </View>

      {/* the bulb: a white circle in a black ring that flows from tab to tab */}
      <Animated.View
        pointerEvents="none"
        style={{
          position: 'absolute',
          top: -RISE,
          width: BULB_W,
          height: R * 2,
          transform: [
            { translateX: bulbX },
            { scaleX: flow.interpolate({ inputRange: [0, 0.45, 1], outputRange: [1, 1.7, 1] }) },
            { scaleY: flow.interpolate({ inputRange: [0, 0.45, 1], outputRange: [1, 0.84, 1] }) },
          ],
        }}
      >
        <Svg width={BULB_W} height={R * 2} style={{ position: 'absolute' }}>
          <Circle cx={BULB_W / 2} cy={R} r={R} fill={INK} />
          {/* little fillets where the ring meets the bar, so it reads as one body of water */}
          <Path d={`M${BULB_W / 2 - R - 12} ${RISE} Q${BULB_W / 2 - R + 1} ${RISE} ${BULB_W / 2 - R + 3} ${RISE - 12} L${BULB_W / 2 - R + 3} ${RISE} Z`} fill={INK} />
          <Path d={`M${BULB_W / 2 + R + 12} ${RISE} Q${BULB_W / 2 + R - 1} ${RISE} ${BULB_W / 2 + R - 3} ${RISE - 12} L${BULB_W / 2 + R - 3} ${RISE} Z`} fill={INK} />
        </Svg>
        <View
          style={{
            position: 'absolute',
            left: BULB_W / 2 - WHITE,
            top: R - WHITE,
            width: WHITE * 2,
            height: WHITE * 2,
            borderRadius: WHITE,
            backgroundColor: '#fff',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          {state.routes.map((r, i) => (
            <Animated.View key={r.key} style={{ position: 'absolute', opacity: near(i) }}>
              <TabIcon name={r.name as IconName} color={INK} />
            </Animated.View>
          ))}
        </View>
      </Animated.View>

      {/* the tabs themselves: white icons on the bar, labels underneath */}
      <View style={{ flexDirection: 'row', height: BAR }}>
        {state.routes.map((r, i) => {
          const { options } = descriptors[r.key]
          const label = typeof options.title === 'string' ? options.title : r.name
          const focused = state.index === i
          const badge = options.tabBarBadge
          return (
            <Pressable
              key={r.key}
              accessibilityRole="button"
              accessibilityState={{ selected: focused }}
              accessibilityLabel={label}
              onPress={() => navigateToTab(r.key)}
              style={{ flex: 1, alignItems: 'center' }}
            >
              <Animated.View style={{ marginTop: 11, opacity: near(i).interpolate({ inputRange: [0, 1], outputRange: [1, 0] }) }}>
                <TabIcon name={r.name as IconName} color="#fff" />
              </Animated.View>
              <Text style={{ position: 'absolute', bottom: 8, fontFamily: F.cond, fontSize: 11, letterSpacing: 1.8, color: focused ? '#fff' : 'rgba(255,255,255,0.55)' }}>
                {label.toUpperCase()}
              </Text>
              {badge ? (
                <View
                  style={{
                    position: 'absolute',
                    top: 4,
                    left: slot / 2 + 8,
                    minWidth: 18,
                    height: 18,
                    borderRadius: 9,
                    paddingHorizontal: 4,
                    backgroundColor: '#d03b3b',
                    borderWidth: 2,
                    borderColor: INK,
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Text style={{ color: '#fff', fontFamily: F.sans, fontSize: 10 }}>{badge}</Text>
                </View>
              ) : null}
            </Pressable>
          )
        })}
      </View>
    </View>
  )
}
