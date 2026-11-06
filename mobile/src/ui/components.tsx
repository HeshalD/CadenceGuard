import { useEffect, useRef, type ReactNode } from 'react'
import { Animated, Easing, Pressable, RefreshControl, ScrollView, StyleSheet, View, type ViewStyle } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import Svg, { Defs, Path, Pattern, Rect } from 'react-native-svg'
import { F } from '../lib/fonts'
import { agoMs } from '../lib/sensors'
import type { Resource } from '../lib/useResource'
import type { Severity } from '../lib/types'
import { Eyebrow, Icon, INK, Mark, MUTE, PillButton, RULE, Tag } from './brand'
import { pauseClock } from './landing/clock'
import { TopBar } from './Profile'
import { useWaterClock } from './landing/useWaterClock'
import { Text } from './Text'
import { colors, radius, severityColor } from './theme'

/** Distance between pluses. The website uses 32; the app spreads them a little further apart. */
const PLUS_TILE = 44

/** The website's plus-matrix, drawn behind a screen. */
export function PlusBackground() {
  return (
    <Svg style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <Pattern id="plus" width={PLUS_TILE} height={PLUS_TILE} patternUnits="userSpaceOnUse">
          <Path d={`M${PLUS_TILE / 2} ${PLUS_TILE / 2 - 3}v6M${PLUS_TILE / 2 - 3} ${PLUS_TILE / 2}h6`} stroke={colors.plus} strokeWidth={1} strokeLinecap="round" fill="none" />
        </Pattern>
      </Defs>
      <Rect width="100%" height="100%" fill="#fff" />
      <Rect width="100%" height="100%" fill="url(#plus)" />
    </Svg>
  )
}

interface ScreenProps {
  children: ReactNode
  resource?: Resource<unknown>
  /** A main screen: draws below the status bar with the CadenceGuard logo and name at the top. */
  padTop?: boolean
  /** Runs the drawn water animations (for screens that use a WaterWord). */
  water?: boolean
}

/** A scrolling screen on the plus background with pull-to-refresh and the offline notice. Every main screen starts
 * with the same CadenceGuard header, so the app looks like one thing. */
export function Screen({ children, resource, padTop = true, water }: ScreenProps) {
  const insets = useSafeAreaInsets()
  return (
    <View style={{ flex: 1, backgroundColor: '#fff' }}>
      <PlusBackground />
      {water ? <WaterClock /> : null}
      <ScrollView
        scrollEventThrottle={50}
        onScroll={water ? () => pauseClock(220) : undefined}
        contentContainerStyle={{ padding: 20, paddingTop: padTop ? insets.top + 14 : 20, paddingBottom: 40, gap: 16 }}
        refreshControl={resource ? <RefreshControl refreshing={resource.refreshing} onRefresh={resource.refresh} /> : undefined}
      >
        {padTop ? <TopBar /> : null}
        {resource && <StaleBanner resource={resource} />}
        {children}
      </ScrollView>
    </View>
  )
}

function WaterClock() {
  useWaterClock()
  return null
}

export function StaleBanner({ resource }: { resource: Resource<unknown> }) {
  if (resource.error && resource.data === undefined) return null
  if (resource.stale && resource.fetchedAt)
    return (
      <View style={[styles.banner, { backgroundColor: colors.warnBg, borderColor: '#f1d99a' }]}>
        <Icon name="info" size={18} color={colors.warnInk} />
        <Text style={{ flex: 1, color: colors.warnInk, fontSize: 14, lineHeight: 20 }}>
          Offline. Showing what was saved {agoMs(resource.fetchedAt)}. Pull down to retry.
        </Text>
      </View>
    )
  if (resource.error)
    return (
      <View style={[styles.banner, { backgroundColor: colors.badBg, borderColor: '#f0b9b9' }]}>
        <Icon name="alert" size={18} color={colors.badInk} />
        <Text style={{ flex: 1, color: colors.badInk, fontSize: 14, lineHeight: 20 }}>Could not refresh: {resource.error}</Text>
      </View>
    )
  return null
}

/** A page title: grey capitals above, big italic below, as on the website. */
export function Title({ children, sub, eyebrow }: { children: ReactNode; sub?: string; eyebrow?: string }) {
  return (
    <View style={{ gap: 6 }}>
      {eyebrow ? <Eyebrow>{eyebrow}</Eyebrow> : null}
      <Text style={styles.h1}>{children}</Text>
      {sub ? <Text style={styles.mute}>{sub}</Text> : null}
    </View>
  )
}

export function H2({ children }: { children: ReactNode }) {
  return <Text style={styles.h2}>{children}</Text>
}

export function Card({ children, style, onPress, accent }: { children: ReactNode; style?: ViewStyle; onPress?: () => void; accent?: string }) {
  const body = (
    <>
      {accent ? <View style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 7, backgroundColor: accent }} /> : null}
      {children}
    </>
  )
  const base = [styles.card, accent ? { paddingLeft: 22 } : null, style]
  if (!onPress) return <View style={base}>{body}</View>
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [base, pressed && { opacity: 0.7 }]} accessibilityRole="button">
      {body}
    </Pressable>
  )
}

/** A severity tag: a coloured dot and the word, outlined in ink. */
export function Pill({ severity, label }: { severity: Severity; label?: string }) {
  return <Tag dot={severityColor(severity)}>{label ?? severity}</Tag>
}

export function Dot({ color }: { color: string }) {
  return <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color }} />
}

export function Button({
  title,
  onPress,
  kind = 'solid',
  disabled,
  busy,
}: {
  title: string
  onPress: () => void
  kind?: 'solid' | 'ghost' | 'danger'
  disabled?: boolean
  busy?: boolean
}) {
  return (
    <PillButton
      title={busy ? 'Please wait…' : title}
      onPress={onPress}
      solid={kind === 'solid'}
      disabled={disabled || busy}
      color={kind === 'danger' ? colors.bad : INK}
    />
  )
}

export function Chip({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      style={[styles.chip, selected && { backgroundColor: INK }]}
    >
      <Text style={{ fontFamily: F.cond, color: selected ? '#fff' : INK, fontSize: 13, letterSpacing: 1.8 }}>{label.toUpperCase()}</Text>
    </Pressable>
  )
}

export function ChipRow({ children }: { children: ReactNode }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -20 }} contentContainerStyle={{ gap: 8, paddingVertical: 2, paddingHorizontal: 20 }}>
      {children}
    </ScrollView>
  )
}

/** The logo breathing, in place of a spinner. */
export function Loading() {
  const v = useRef(new Animated.Value(0)).current
  useEffect(() => {
    const run = Animated.loop(
      Animated.sequence([
        Animated.timing(v, { toValue: 1, duration: 900, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        Animated.timing(v, { toValue: 0, duration: 900, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      ]),
    )
    run.start()
    return () => run.stop()
  }, [v])
  return (
    <View style={{ padding: 40, alignItems: 'center' }}>
      <Animated.View style={{ opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.25, 1] }) }}>
        <Mark size={44} />
      </Animated.View>
    </View>
  )
}

export function ErrorView({ resource }: { resource: Resource<unknown> }) {
  if (!resource.error || resource.data !== undefined) return null
  return (
    <Card style={{ borderColor: colors.bad }}>
      <View style={styles.row}>
        <Icon name="alert" size={20} color={colors.badInk} />
        <Text style={{ flex: 1, color: colors.badInk, fontSize: 15, lineHeight: 22 }}>{resource.error}</Text>
      </View>
      <Button title="Try again" kind="ghost" onPress={resource.refresh} />
    </Card>
  )
}

export function Empty({ children, icon = 'drop' }: { children: ReactNode; icon?: Parameters<typeof Icon>[0]['name'] }) {
  return (
    <View style={{ alignItems: 'center', gap: 12, padding: 28 }}>
      <View style={{ width: 64, height: 64, borderRadius: 32, borderWidth: 2, borderColor: INK, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }}>
        <Icon name={icon} size={30} />
      </View>
      <Text style={{ fontFamily: F.it, fontSize: 20, lineHeight: 28, color: INK, textAlign: 'center' }}>{children}</Text>
    </View>
  )
}

export const styles = StyleSheet.create({
  h1: { fontFamily: F.it, fontSize: 44, lineHeight: 56, color: INK },
  h2: { fontFamily: F.it, fontSize: 26, lineHeight: 34, color: INK, marginTop: 6 },
  mute: { color: MUTE, fontSize: 14, lineHeight: 20 },
  body: { color: '#2b2b2a', fontSize: 15, lineHeight: 22 },
  card: {
    backgroundColor: '#fff',
    borderRadius: 18,
    borderWidth: 2,
    borderColor: INK,
    padding: 16,
    gap: 8,
    overflow: 'hidden',
  },
  pill: { alignSelf: 'flex-start', borderWidth: 1.5, borderColor: INK, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 3 },
  button: {
    minHeight: 48,
    paddingHorizontal: 24,
    borderRadius: 999,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 999,
    borderWidth: 1.5,
    borderColor: INK,
    backgroundColor: '#fff',
  },
  banner: { padding: 12, borderRadius: 14, borderWidth: 1.5, flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  rule: { height: 1, backgroundColor: RULE },
})

// Keep the old import path working for screens that still read radius from here.
export { radius }
