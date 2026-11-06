import type { ReactNode } from 'react'
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, type ViewStyle } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import Svg, { Defs, Path, Pattern, Rect } from 'react-native-svg'
import { agoMs } from '../lib/sensors'
import type { Resource } from '../lib/useResource'
import type { Severity } from '../lib/types'
import { colors, radius, severityBg, severityColor, severityInk } from './theme'

/** The website's plus-matrix, drawn behind a screen. */
export function PlusBackground() {
  return (
    <Svg style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <Pattern id="plus" width={32} height={32} patternUnits="userSpaceOnUse">
          <Path d="M16 13v6M13 16h6" stroke={colors.plus} strokeWidth={1} strokeLinecap="round" fill="none" />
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
  /** Draw below the status bar and above the tab bar automatically. */
  padTop?: boolean
}

/** A scrolling screen on the plus background with pull-to-refresh and the offline notice. */
export function Screen({ children, resource, padTop = true }: ScreenProps) {
  const insets = useSafeAreaInsets()
  return (
    <View style={{ flex: 1, backgroundColor: '#fff' }}>
      <PlusBackground />
      <ScrollView
        contentContainerStyle={{ padding: 16, paddingTop: padTop ? insets.top + 12 : 16, paddingBottom: 40, gap: 12 }}
        refreshControl={resource ? <RefreshControl refreshing={resource.refreshing} onRefresh={resource.refresh} /> : undefined}
      >
        {resource && <StaleBanner resource={resource} />}
        {children}
      </ScrollView>
    </View>
  )
}

export function StaleBanner({ resource }: { resource: Resource<unknown> }) {
  if (resource.error && resource.data === undefined) return null
  if (resource.stale && resource.fetchedAt)
    return (
      <View style={[styles.banner, { backgroundColor: colors.warnBg, borderColor: '#f1d99a' }]}>
        <Text style={{ color: colors.warnInk, fontSize: 13 }}>
          Offline. Showing what was saved {agoMs(resource.fetchedAt)}. Pull down to retry.
        </Text>
      </View>
    )
  if (resource.error)
    return (
      <View style={[styles.banner, { backgroundColor: colors.badBg, borderColor: '#f0b9b9' }]}>
        <Text style={{ color: colors.badInk, fontSize: 13 }}>Could not refresh: {resource.error}</Text>
      </View>
    )
  return null
}

export function Title({ children, sub }: { children: ReactNode; sub?: string }) {
  return (
    <View style={{ gap: 2 }}>
      <Text style={styles.h1}>{children}</Text>
      {sub ? <Text style={styles.mute}>{sub}</Text> : null}
    </View>
  )
}

export function H2({ children }: { children: ReactNode }) {
  return <Text style={styles.h2}>{children}</Text>
}

export function Card({ children, style, onPress, accent }: { children: ReactNode; style?: ViewStyle; onPress?: () => void; accent?: string }) {
  const inner = [styles.card, accent ? { borderLeftColor: accent, borderLeftWidth: 4 } : null, style]
  if (!onPress) return <View style={inner}>{children}</View>
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [inner, pressed && { opacity: 0.7 }]} accessibilityRole="button">
      {children}
    </Pressable>
  )
}

export function Pill({ severity, label }: { severity: Severity; label?: string }) {
  return (
    <View style={[styles.pill, { backgroundColor: severityBg(severity), borderColor: severityColor(severity) + '66' }]}>
      <Text style={{ color: severityInk(severity), fontSize: 12 }}>{label ?? severity}</Text>
    </View>
  )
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
  const solid = kind === 'solid'
  const danger = kind === 'danger'
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || busy}
      accessibilityRole="button"
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: solid ? colors.ink : '#fff',
          borderColor: danger ? colors.bad : colors.ink,
          opacity: disabled ? 0.4 : pressed ? 0.75 : 1,
        },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={solid ? '#fff' : colors.ink} />
      ) : (
        <Text style={{ color: solid ? '#fff' : danger ? colors.bad : colors.ink, fontSize: 15 }}>{title}</Text>
      )}
    </Pressable>
  )
}

export function Chip({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      style={[styles.chip, selected && { backgroundColor: colors.ink, borderColor: colors.ink }]}
    >
      <Text style={{ color: selected ? '#fff' : colors.ink, fontSize: 13 }}>{label}</Text>
    </Pressable>
  )
}

export function ChipRow({ children }: { children: ReactNode }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8, paddingVertical: 2 }}>
      {children}
    </ScrollView>
  )
}

export function Loading() {
  return (
    <View style={{ padding: 40, alignItems: 'center' }}>
      <ActivityIndicator color={colors.ink} />
    </View>
  )
}

export function ErrorView({ resource }: { resource: Resource<unknown> }) {
  if (!resource.error || resource.data !== undefined) return null
  return (
    <Card style={{ borderColor: '#f0b9b9' }}>
      <Text style={{ color: colors.badInk }}>{resource.error}</Text>
      <View style={{ height: 10 }} />
      <Button title="Try again" kind="ghost" onPress={resource.refresh} />
    </Card>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <Text style={[styles.mute, { textAlign: 'center', padding: 24 }]}>{children}</Text>
}

export const styles = StyleSheet.create({
  h1: { fontSize: 28, color: colors.ink },
  h2: { fontSize: 18, color: colors.ink, marginTop: 6 },
  mute: { color: colors.mute, fontSize: 13, lineHeight: 18 },
  body: { color: colors.ink2, fontSize: 14, lineHeight: 20 },
  card: {
    backgroundColor: '#fff',
    borderRadius: radius.m,
    borderWidth: 1,
    borderColor: colors.line,
    padding: 14,
    gap: 6,
  },
  pill: { alignSelf: 'flex-start', borderWidth: 1, borderRadius: 999, paddingHorizontal: 9, paddingVertical: 1 },
  button: {
    minHeight: 44,
    paddingHorizontal: 18,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: '#fff',
  },
  banner: { padding: 10, borderRadius: 8, borderWidth: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
})
