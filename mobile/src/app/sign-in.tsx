import { useState } from 'react'
import { KeyboardAvoidingView, Platform, ScrollView, TextInput, View } from 'react-native'
import { Text } from '../ui/Text'
import { ApiError, OfflineError } from '../lib/http'
import { useAuth } from '../lib/auth'
import { BrandHeader, Eyebrow } from '../ui/brand'
import { Button, PlusBackground, styles } from '../ui/components'
import { colors } from '../ui/theme'

export default function SignIn() {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit() {
    setBusy(true)
    setError(null)
    try {
      await signIn(email, password)
    } catch (e) {
      setError(
        e instanceof OfflineError
          ? 'Cannot reach the server. Check your connection.'
          : e instanceof ApiError
            ? e.message
            : 'Could not sign in.',
      )
      setBusy(false)
    }
  }

  return (
    <View style={{ flex: 1 }}>
      <PlusBackground />
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: 24 }} keyboardShouldPersistTaps="handled">
          <View style={[styles.card, { gap: 14, padding: 22 }]}>
            <BrandHeader />
            <Eyebrow>Sign in</Eyebrow>
            <Text style={styles.mute}>Use the account you use on the website.</Text>
            <View style={{ gap: 5 }}>
              <Text style={{ color: colors.ink2, fontSize: 13 }}>Email</Text>
              <TextInput
                value={email}
                onChangeText={setEmail}
                autoCapitalize="none"
                autoComplete="email"
                keyboardType="email-address"
                textContentType="username"
                style={input}
                accessibilityLabel="Email"
              />
            </View>
            <View style={{ gap: 5 }}>
              <Text style={{ color: colors.ink2, fontSize: 13 }}>Password</Text>
              <TextInput
                value={password}
                onChangeText={setPassword}
                secureTextEntry
                autoComplete="current-password"
                textContentType="password"
                style={input}
                accessibilityLabel="Password"
                onSubmitEditing={submit}
              />
            </View>
            {error ? (
              <View style={{ backgroundColor: colors.badBg, borderRadius: 8, padding: 10 }}>
                <Text style={{ color: colors.badInk, fontSize: 14 }}>{error}</Text>
              </View>
            ) : null}
            <Button title="Sign in" onPress={submit} busy={busy} disabled={!email || !password} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </View>
  )
}

const input = {
  height: 50,
  borderWidth: 2,
  borderColor: '#0b0b0b',
  borderRadius: 14,
  paddingHorizontal: 14,
  fontFamily: 'Coolvetica',
  fontSize: 16,
  backgroundColor: '#fff',
  color: colors.ink,
} as const
