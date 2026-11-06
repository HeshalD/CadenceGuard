import { Text as RNText, type TextProps } from 'react-native'
import { F } from '../lib/fonts'

/** Every piece of text in the app uses the website's font unless a style says otherwise, so no screen falls back
 * to the phone's own font. Import this instead of Text from react-native. */
export function Text({ style, ...rest }: TextProps) {
  return <RNText {...rest} style={[{ fontFamily: F.sans }, style]} />
}
