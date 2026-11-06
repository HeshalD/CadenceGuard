import { createContext, useContext, useEffect, useRef, type ReactNode } from 'react'
import { Animated, Easing, useWindowDimensions, View, type StyleProp, type ViewStyle } from 'react-native'
import { splashExit } from '../../lib/splashState'

const INK = '#0b0b0b'

export interface ScrollInfo {
  scrollY: Animated.Value
  /** The latest scroll offset as a plain number, for checks that run once. */
  offset: { current: number }
  /** Called with the scroll offset on every scroll event; returns the unsubscribe function. */
  subscribe: (fn: (y: number) => void) => () => void
  viewH: number
}

export const ScrollContext = createContext<ScrollInfo | null>(null)

/** Fades and lifts its children in the first time they scroll into view, like the website's sections.
 * It must be a direct child of the scrolling content, because it compares its own position with the scroll offset. */
export function Reveal({ children, style, onY }: { children: ReactNode; style?: StyleProp<ViewStyle>; onY?: (y: number) => void }) {
  const sc = useContext(ScrollContext)
  const p = useRef(new Animated.Value(0)).current
  const y = useRef<number | null>(null)
  const done = useRef(false)

  const check = (offset: number) => {
    if (done.current || y.current === null || !sc) return
    if (offset + sc.viewH * 0.92 > y.current) {
      done.current = true
      Animated.timing(p, { toValue: 1, duration: 850, easing: Easing.bezier(0.2, 0.7, 0.2, 1), useNativeDriver: true }).start()
    }
  }

  useEffect(() => {
    if (!sc) return
    return sc.subscribe(check)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc])

  return (
    <Animated.View
      onLayout={(e) => {
        y.current = e.nativeEvent.layout.y
        onY?.(e.nativeEvent.layout.y)
        check(sc?.offset.current ?? 0)
      }}
      style={[style, { opacity: p, transform: [{ translateY: p.interpolate({ inputRange: [0, 1], outputRange: [32, 0] }) }] }]}
    >
      {children}
    </Animated.View>
  )
}

/** Rises into place together with the splash logo, further-down parts travelling a little further for depth.
 * Once the splash is gone it is simply in place. */
export function RiseWithSplash({ order = 0, children, style }: { order?: number; children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const { height } = useWindowDimensions()
  return (
    <Animated.View
      style={[
        style,
        {
          opacity: splashExit.interpolate({ inputRange: [0, 0.25, 1], outputRange: [0, 1, 1] }),
          transform: [{ translateY: splashExit.interpolate({ inputRange: [0, 1], outputRange: [height * (0.55 + 0.1 * order), 0] }) }],
        },
      ]}
    >
      {children}
    </Animated.View>
  )
}

/** A riser pipe at the screen edge that fills with water as the page scrolls. */
export function FlowRail({ scrollY, maxScroll }: { scrollY: Animated.Value; maxScroll: number }) {
  const { height } = useWindowDimensions()
  const railH = Math.round(height * 0.34)
  // Moves a full-height bar up into view as you scroll: a transform, so it runs on the native thread.
  const lift = scrollY.interpolate({ inputRange: [0, Math.max(maxScroll, 1)], outputRange: [-(railH - 4), 0], extrapolate: 'clamp' })
  const dripAt = scrollY.interpolate({ inputRange: [0, Math.max(maxScroll, 1)], outputRange: [0, railH - 4], extrapolate: 'clamp' })
  const drip = useRef(new Animated.Value(0)).current

  useEffect(() => {
    const run = Animated.loop(Animated.timing(drip, { toValue: 1, duration: 1200, easing: Easing.in(Easing.ease), useNativeDriver: true }))
    run.start()
    return () => run.stop()
  }, [drip])

  return (
    <Animated.View
      pointerEvents="none"
      style={{
        position: 'absolute',
        left: 5,
        top: (height - railH) / 2 - 40,
        width: 10,
        height: railH,
        borderWidth: 2,
        borderColor: INK,
        borderRadius: 999,
        backgroundColor: '#fff',
        overflow: 'hidden',
        opacity: splashExit.interpolate({ inputRange: [0, 0.7, 1], outputRange: [0, 0, 1] }),
      }}
    >
      <Animated.View style={{ position: 'absolute', left: 0, right: 0, top: 0, height: railH, backgroundColor: INK, transform: [{ translateY: lift }] }} />
      <Animated.View style={{ position: 'absolute', left: 0, right: 0, top: 0, transform: [{ translateY: dripAt }] }}>
        <Animated.View
          style={{
            alignSelf: 'center',
            width: 4,
            height: 4,
            borderRadius: 2,
            backgroundColor: INK,
            opacity: drip.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }),
            transform: [{ translateY: drip.interpolate({ inputRange: [0, 1], outputRange: [0, 22] }) }],
          }}
        />
      </Animated.View>
    </Animated.View>
  )
}

export function Spacer({ h }: { h: number }) {
  return <View style={{ height: h }} />
}
