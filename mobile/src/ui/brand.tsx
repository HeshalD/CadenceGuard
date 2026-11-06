import { useEffect, useRef, type ReactNode } from 'react'
import { Animated, Easing, Pressable, View, type StyleProp, type ViewStyle } from 'react-native'
import Svg, { Circle, G, Path } from 'react-native-svg'
import { F } from '../lib/fonts'
import { Text } from './Text'

// The pieces every screen shares, so the whole app speaks the website's language: the logo and wordmark at the top,
// grey capital eyebrows, italic titles, ink-outlined pills and tags.

export const INK = '#0b0b0b'
export const MUTE = '#5c5c5a'
export const RULE = 'rgba(11,11,11,0.14)'

/** The CadenceGuard mark, drawn in ink. */
export function Mark({ size, color = INK }: { size: number; color?: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 200 200">
      <G fill="none" stroke={color} strokeWidth={11} strokeLinecap="round" strokeLinejoin="round">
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
}

/** The logo and wordmark that sit at the top of every main screen. */
export function BrandHeader() {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
      <Mark size={32} />
      <Text style={{ fontFamily: F.it, fontSize: 24, lineHeight: 32, color: INK }}>CadenceGuard</Text>
    </View>
  )
}

/** Small grey capitals with wide spacing, above a title. */
export function Eyebrow({ children, color = MUTE }: { children: string; color?: string }) {
  return <Text style={{ fontFamily: F.cond, fontSize: 13, letterSpacing: 2.6, color }}>{children.toUpperCase()}</Text>
}

/** A pill outlined in ink, with an optional coloured dot. */
export function Tag({ children, dot, solid }: { children: string; dot?: string; solid?: boolean }) {
  return (
    <View
      style={{
        alignSelf: 'flex-start',
        flexDirection: 'row',
        alignItems: 'center',
        gap: 7,
        borderWidth: 1.5,
        borderColor: INK,
        borderRadius: 999,
        paddingHorizontal: 12,
        paddingVertical: 4,
        backgroundColor: solid ? INK : '#fff',
      }}
    >
      {dot ? <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: dot }} /> : null}
      <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.8, color: solid ? '#fff' : INK }}>{children.toUpperCase()}</Text>
    </View>
  )
}

export function PillButton({
  title,
  solid,
  onPress,
  disabled,
  style,
  color = INK,
}: {
  title: string
  solid?: boolean
  onPress: () => void
  disabled?: boolean
  style?: StyleProp<ViewStyle>
  color?: string
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      style={({ pressed }) => [
        {
          height: 48,
          paddingHorizontal: 24,
          borderRadius: 999,
          borderWidth: 2,
          borderColor: color,
          backgroundColor: solid ? color : '#fff',
          alignItems: 'center',
          justifyContent: 'center',
          opacity: disabled ? 0.4 : pressed ? 0.7 : 1,
        },
        style,
      ]}
    >
      <Text style={{ fontFamily: F.cond, fontSize: 14, letterSpacing: 2, color: solid ? '#fff' : color }}>{title.toUpperCase()}</Text>
    </Pressable>
  )
}

/** Lifts its children into place when it first appears, one after another by `index`, like the website's sections. */
export function Rise({ children, index = 0, style }: { children: ReactNode; index?: number; style?: StyleProp<ViewStyle> }) {
  const v = useRef(new Animated.Value(0)).current
  useEffect(() => {
    Animated.timing(v, { toValue: 1, duration: 700, delay: Math.min(index, 8) * 80, easing: Easing.bezier(0.2, 0.7, 0.2, 1), useNativeDriver: true }).start()
  }, [v, index])
  return (
    <Animated.View style={[style, { opacity: v, transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [28, 0] }) }] }]}>
      {children}
    </Animated.View>
  )
}

export type IconName = 'bell' | 'check' | 'eye' | 'alert' | 'drop' | 'info' | 'pump' | 'chevron' | 'user' | 'close' | 'pulse' | 'up' | 'down' | 'flat'

/** Small line icons in the same thin, rounded style as the menu icons. */
export function Icon({ name, size = 20, color = INK }: { name: IconName; size?: number; color?: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      {name === 'bell' && (
        <>
          <Path d="M12 2.8 V4.4" />
          <Path d="M5.4 16.8 H18.6 L17 14.8 V10.6 A5 5 0 0 0 7 10.6 V14.8 Z" />
          <Path d="M12 18.4 C13 19.6 13.5 20.1 13.5 20.7 A1.5 1.5 0 0 1 10.5 20.7 C10.5 20.1 11 19.6 12 18.4 Z" />
        </>
      )}
      {name === 'check' && (
        <>
          <Circle cx={12} cy={12} r={9} />
          <Path d="M7.8 12.4 L10.7 15.2 L16.4 9" />
        </>
      )}
      {name === 'eye' && (
        <>
          <Path d="M2.5 12 C5 7.5 8.3 5.5 12 5.5 C15.7 5.5 19 7.5 21.5 12 C19 16.5 15.7 18.5 12 18.5 C8.3 18.5 5 16.5 2.5 12 Z" />
          <Circle cx={12} cy={12} r={2.8} />
        </>
      )}
      {name === 'alert' && (
        <>
          <Path d="M12 3.5 L21.2 19.5 H2.8 Z" />
          <Path d="M12 9.8 V14.2" />
          <Circle cx={12} cy={16.9} r={0.6} fill={color} />
        </>
      )}
      {name === 'drop' && (
        <>
          <Path d="M12 3 C16 8.5 19 11.5 19 15 A7 7 0 0 1 5 15 C5 11.5 8 8.5 12 3 Z" />
          <Path d="M12 9.5 V14" />
          <Circle cx={12} cy={16.8} r={0.6} fill={color} />
        </>
      )}
      {name === 'info' && (
        <>
          <Circle cx={12} cy={12} r={9} />
          <Path d="M12 11 V16.2" />
          <Circle cx={12} cy={7.9} r={0.6} fill={color} />
        </>
      )}
      {name === 'pump' && (
        <>
          <Circle cx={12} cy={12} r={6.5} />
          <Path d="M12 5.5 V2.5 M12 21.5 V18.5 M5.5 12 H2.5 M21.5 12 H18.5" />
          <Path d="M12 12 L15 9.5 M12 12 L9 14.5" />
        </>
      )}
      {name === 'chevron' && <Path d="M9 5.5 L15.5 12 L9 18.5" />}
      {name === 'user' && (
        <>
          <Circle cx={12} cy={8.5} r={3.8} />
          <Path d="M4.5 20.5 C4.8 16.6 8 14.4 12 14.4 C16 14.4 19.2 16.6 19.5 20.5" />
        </>
      )}
      {name === 'pulse' && <Path d="M2.5 12.5 H7 L9.2 6.5 L12.6 18 L15 10 L16.6 12.5 H21.5" />}
      {name === 'up' && <Path d="M5 15.5 L12 8 L19 15.5" />}
      {name === 'down' && <Path d="M5 8.5 L12 16 L19 8.5" />}
      {name === 'flat' && <Path d="M4.5 12 H19.5" />}
      {name === 'close' && <Path d="M6 6 L18 18 M18 6 L6 18" />}
    </Svg>
  )
}
