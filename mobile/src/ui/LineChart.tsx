import { useMemo, useState } from 'react'
import { Text, View } from 'react-native'
import Svg, { G, Line, Path, Text as SvgText } from 'react-native-svg'
import { formatValue } from '../lib/sensors'
import { colors } from './theme'

interface Props {
  points: { t: string; v: number }[]
  unit: string
  height?: number
}

const PAD = { l: 44, r: 8, t: 10, b: 22 }
const MAX_POINTS = 240

/** A plain line chart. Long series are thinned so a 24 hour chart stays cheap to draw. */
export default function LineChart({ points, unit, height = 190 }: Props) {
  const [width, setWidth] = useState(0)

  const prepared = useMemo(() => {
    const clean = points.filter((p) => Number.isFinite(p.v))
    if (clean.length <= MAX_POINTS) return clean
    const step = clean.length / MAX_POINTS
    return Array.from({ length: MAX_POINTS }, (_, i) => clean[Math.floor(i * step)])
  }, [points])

  const chart = useMemo(() => {
    if (!width || prepared.length < 2) return null
    const xs = prepared.map((p) => new Date(p.t).getTime())
    const ys = prepared.map((p) => p.v)
    const x0 = xs[0]
    const x1 = xs[xs.length - 1]
    let lo = Math.min(...ys)
    let hi = Math.max(...ys)
    if (lo === hi) {
      lo -= 1
      hi += 1
    }
    const pad = (hi - lo) * 0.08
    lo -= pad
    hi += pad
    const w = width - PAD.l - PAD.r
    const h = height - PAD.t - PAD.b
    const sx = (x: number) => PAD.l + ((x - x0) / Math.max(1, x1 - x0)) * w
    const sy = (y: number) => PAD.t + (1 - (y - lo) / (hi - lo)) * h
    const d = prepared.map((p, i) => `${i ? 'L' : 'M'}${sx(xs[i]).toFixed(1)} ${sy(p.v).toFixed(1)}`).join(' ')
    return { d, lo, hi, x0, x1, h, w }
  }, [prepared, width, height])

  const time = (ms: number) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

  return (
    <View onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={{ height }}>
      {chart ? (
        <Svg width={width} height={height}>
          {[0, 0.5, 1].map((f) => {
            const y = PAD.t + f * chart.h
            const value = chart.hi - f * (chart.hi - chart.lo)
            return (
              <G key={f}>
                <Line x1={PAD.l} x2={width - PAD.r} y1={y} y2={y} stroke={colors.line} strokeWidth={1} />
                <SvgText x={PAD.l - 6} y={y + 4} fontSize={10} fill={colors.mute} textAnchor="end">
                  {formatValue(value)}
                </SvgText>
              </G>
            )
          })}
          <Path d={chart.d} stroke={colors.ink} strokeWidth={1.8} fill="none" strokeLinejoin="round" strokeLinecap="round" />
          <SvgText x={PAD.l} y={height - 6} fontSize={10} fill={colors.mute}>
            {time(chart.x0)}
          </SvgText>
          <SvgText x={width - PAD.r} y={height - 6} fontSize={10} fill={colors.mute} textAnchor="end">
            {time(chart.x1)}
          </SvgText>
        </Svg>
      ) : (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: colors.mute, fontSize: 13 }}>
            {prepared.length < 2 ? 'Not enough readings in this range.' : ''}
          </Text>
        </View>
      )}
      <Text style={{ position: 'absolute', right: 8, top: 0, color: colors.mute, fontSize: 11 }}>{unit}</Text>
    </View>
  )
}
