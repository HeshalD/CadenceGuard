import { useRouter } from 'expo-router'
import { useEffect, useRef } from 'react'
import { Animated, Easing, Pressable, View } from 'react-native'
import { F } from '../lib/fonts'
import { ago } from '../lib/sensors'
import type { AlertItem, Severity } from '../lib/types'
import { Icon, INK, MUTE, Tag, type IconName } from './brand'
import { Text } from './Text'
import { colors, severityBg, severityColor, severityInk } from './theme'

const SEVERITY_ICON: Record<Severity, IconName> = { critical: 'alert', warning: 'drop', info: 'info' }

/** An alert as a card in the website's style: a round severity badge, an italic title, outlined tags, and a line
 * that says where it stands. It lifts in when it first appears. */
export function AlertRow({ a, index = 0 }: { a: AlertItem; index?: number }) {
  const router = useRouter()
  const rise = useRef(new Animated.Value(0)).current
  useEffect(() => {
    Animated.timing(rise, { toValue: 1, duration: 700, delay: Math.min(index, 8) * 70, easing: Easing.bezier(0.2, 0.7, 0.2, 1), useNativeDriver: true }).start()
  }, [rise, index])

  const resolved = a.status === 'resolved'
  const stand: { icon: IconName; text: string } = resolved
    ? { icon: 'check', text: `Resolved ${ago(a.resolved_at)}` }
    : a.status === 'acknowledged'
      ? { icon: 'eye', text: `Acknowledged by ${a.acknowledged_by ?? 'someone'}` }
      : { icon: 'bell', text: 'Not acknowledged yet' }

  return (
    <Animated.View style={{ opacity: rise, transform: [{ translateY: rise.interpolate({ inputRange: [0, 1], outputRange: [28, 0] }) }] }}>
      <Pressable
        onPress={() => router.push({ pathname: '/alert/[id]', params: { id: a.id } })}
        accessibilityRole="button"
        style={({ pressed }) => ({
          backgroundColor: '#fff',
          borderWidth: 2,
          borderColor: INK,
          borderRadius: 18,
          padding: 16,
          gap: 10,
          opacity: pressed ? 0.75 : resolved ? 0.7 : 1,
        })}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <View
            style={{
              width: 46,
              height: 46,
              borderRadius: 23,
              borderWidth: 2,
              borderColor: severityColor(a.severity),
              backgroundColor: severityBg(a.severity),
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Icon name={SEVERITY_ICON[a.severity]} size={24} color={severityInk(a.severity)} />
          </View>
          <View style={{ flex: 1, gap: 4 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <Tag dot={severityColor(a.severity)}>{a.severity}</Tag>
              {a.pump_name ? (
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                  <Icon name="pump" size={15} color={MUTE} />
                  <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>{a.pump_name.toUpperCase()}</Text>
                </View>
              ) : null}
            </View>
          </View>
          <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: MUTE }}>{ago(a.opened_at).toUpperCase()}</Text>
        </View>

        <Text style={{ fontFamily: F.it, fontSize: 23, lineHeight: 30, color: INK }}>{a.title}</Text>
        <Text style={{ fontSize: 15, lineHeight: 22, color: '#2b2b2a' }} numberOfLines={2}>
          {a.message}
        </Text>

        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: 1, borderTopColor: 'rgba(11,11,11,0.14)', paddingTop: 10 }}>
          <Icon name={stand.icon} size={18} color={resolved ? colors.good : INK} />
          <Text style={{ flex: 1, fontFamily: F.cond, fontSize: 12.5, letterSpacing: 1.6, color: resolved ? colors.good : INK }}>{stand.text.toUpperCase()}</Text>
          <Icon name="chevron" size={18} color={MUTE} />
        </View>
      </Pressable>
    </Animated.View>
  )
}
