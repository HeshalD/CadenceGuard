import Svg, { Defs, LinearGradient, Stop, Text as SvgText } from 'react-native-svg'
import { F } from '../../lib/fonts'
import { useClock } from './clock'

const INK = '#0b0b0b'

/**
 * A word drawn as a glass vessel with water sloshing inside it, like the website's "wear." The water level rises
 * and falls slowly while its surface tilts back and forth.
 */
export function WaterWord({ text, size }: { text: string; size: number }) {
  const t = useClock()
  const w = size * 0.52 * text.length + size * 0.3
  const h = size * 1.3 // room below the baseline for descenders
  const base = size * 0.86 // text baseline
  const xHeight = size * 0.5 // the letters of "wear." stand about half the font size tall

  // 0 = empty to 1 = full, easing between about a third and four fifths over eight seconds
  const level = 0.33 + 0.45 * (0.5 - 0.5 * Math.cos((2 * Math.PI * t) / 8))
  const tilt = 0.16 * Math.sin((2 * Math.PI * t) / 2.6)
  const cx = w / 2
  const cy = base - xHeight * level
  // The gradient runs along the surface's normal: clear above the water line, ink below it.
  const nx = -Math.sin(tilt)
  const ny = Math.cos(tilt)
  const reach = size

  return (
    <Svg width={w} height={h}>
      <Defs>
        <LinearGradient id="water" gradientUnits="userSpaceOnUse" x1={cx - nx * reach} y1={cy - ny * reach} x2={cx + nx * reach} y2={cy + ny * reach}>
          <Stop offset="0" stopColor={INK} stopOpacity="0" />
          <Stop offset="0.5" stopColor={INK} stopOpacity="0" />
          <Stop offset="0.5" stopColor={INK} stopOpacity="1" />
          <Stop offset="1" stopColor={INK} stopOpacity="1" />
        </LinearGradient>
      </Defs>
      <SvgText x={2} y={base} fontFamily={F.it} fontSize={size} fill="url(#water)" stroke={INK} strokeWidth={size * 0.024}>
        {text}
      </SvgText>
    </Svg>
  )
}
