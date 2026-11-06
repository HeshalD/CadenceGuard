import { useRouter } from 'expo-router'
import { useEffect, useRef, useState } from 'react'
import { Alert as Dialog, Animated, Easing, Modal, Pressable, useWindowDimensions, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { useAuth } from '../lib/auth'
import { F } from '../lib/fonts'
import { BrandHeader, Eyebrow, Icon, INK, MUTE, PillButton, RULE, Tag } from './brand'
import { Text } from './Text'
import { colors } from './theme'

const initials = (name: string) =>
  name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('')

const ROLE_LABEL = { admin: 'Administrator', operator: 'Operator', viewer: 'Viewer' } as const
const ROLE_DOT = { admin: INK, operator: colors.warn, viewer: colors.good } as const

function Line({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 14, borderTopWidth: 1, borderTopColor: RULE, paddingTop: 12 }}>
      <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 2, color: MUTE, paddingTop: 3 }}>{label.toUpperCase()}</Text>
      <Text style={{ flex: 1, textAlign: 'right', fontSize: 16, lineHeight: 22, color: INK }}>{value}</Text>
    </View>
  )
}

/** A round profile button for the top right of a screen. It opens a sheet with the signed-in user's details and a
 * sign-out button. Shows nothing when nobody is signed in. */
export function ProfileButton() {
  const { user, signOut, offline } = useAuth()
  const router = useRouter()
  const insets = useSafeAreaInsets()
  const { height } = useWindowDimensions()
  const [open, setOpen] = useState(false)
  const slide = useRef(new Animated.Value(0)).current

  useEffect(() => {
    if (open) Animated.timing(slide, { toValue: 1, duration: 420, easing: Easing.bezier(0.2, 0.7, 0.2, 1), useNativeDriver: true }).start()
  }, [open, slide])

  function close(after?: () => void) {
    Animated.timing(slide, { toValue: 0, duration: 220, easing: Easing.in(Easing.ease), useNativeDriver: true }).start(() => {
      setOpen(false)
      after?.()
    })
  }

  function confirmSignOut() {
    Dialog.alert('Sign out?', 'You will stop receiving alerts on this phone until you sign in again.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign out', style: 'destructive', onPress: () => close(() => void signOut()) },
    ])
  }

  if (!user) return null

  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel="Your profile"
        style={({ pressed }) => ({
          width: 44,
          height: 44,
          borderRadius: 22,
          borderWidth: 2,
          borderColor: INK,
          backgroundColor: '#fff',
          alignItems: 'center',
          justifyContent: 'center',
          opacity: pressed ? 0.6 : 1,
        })}
      >
        <Icon name="user" size={24} />
      </Pressable>

      <Modal visible={open} transparent animationType="none" onRequestClose={() => close()} statusBarTranslucent>
        <Animated.View style={{ flex: 1, backgroundColor: 'rgba(11,11,11,0.45)', opacity: slide }}>
          <Pressable style={{ flex: 1 }} onPress={() => close()} accessibilityLabel="Close" />
        </Animated.View>
        <Animated.View
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: '#fff',
            borderTopLeftRadius: 28,
            borderTopRightRadius: 28,
            borderWidth: 2,
            borderBottomWidth: 0,
            borderColor: INK,
            padding: 22,
            paddingBottom: insets.bottom + 22,
            gap: 16,
            transform: [{ translateY: slide.interpolate({ inputRange: [0, 1], outputRange: [Math.min(height * 0.6, 520), 0] }) }],
          }}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <Eyebrow>Your profile</Eyebrow>
            <Pressable
              onPress={() => close()}
              accessibilityRole="button"
              accessibilityLabel="Close"
              style={({ pressed }) => ({ width: 40, height: 40, borderRadius: 20, borderWidth: 2, borderColor: INK, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.6 : 1 })}
            >
              <Icon name="close" size={20} />
            </Pressable>
          </View>

          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 16 }}>
            <View style={{ width: 72, height: 72, borderRadius: 36, backgroundColor: INK, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ fontFamily: F.it, fontSize: 30, lineHeight: 40, color: '#fff' }}>{initials(user.full_name) || '?'}</Text>
            </View>
            <View style={{ flex: 1, gap: 6 }}>
              <Text style={{ fontFamily: F.it, fontSize: 28, lineHeight: 36, color: INK }}>{user.full_name}</Text>
              <Tag dot={ROLE_DOT[user.role]}>{ROLE_LABEL[user.role]}</Tag>
            </View>
          </View>

          <View style={{ gap: 12 }}>
            <Line label="Email" value={user.email} />
            <Line label="Role" value={ROLE_LABEL[user.role]} />
            <Line label="Account" value={user.is_active ? 'Active' : 'Disabled'} />
            <Line label="Connection" value={offline ? 'Offline, showing saved data' : 'Online'} />
          </View>

          <View style={{ gap: 10, marginTop: 4 }}>
            <PillButton title="Signed-in devices" onPress={() => close(() => router.push('/devices'))} />
            <PillButton title="Sign out" color={colors.bad} onPress={confirmSignOut} />
          </View>
        </Animated.View>
      </Modal>
    </>
  )
}

/** The logo and name on the left, the profile button on the right. The top of every main screen. */
export function TopBar() {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
      <BrandHeader />
      <ProfileButton />
    </View>
  )
}
