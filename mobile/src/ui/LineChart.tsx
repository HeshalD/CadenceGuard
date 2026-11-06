import { useEffect, useMemo, useRef, useState } from 'react'
import { Animated, Easing, View } from 'react-native'
import Svg, { Circle, Defs, G, Line, LinearGradient, Path, Stop, Text as SvgText } from 'react-native-svg'
import { F } from '../lib/fonts'
import { formatValue } from '../lib/sensors'
import { INK, MUTE } from './brand'
import { Text } from './Text'

interface Props {
  points: { t: string; v: number }[]
  unit: string
  height?: number
}

const PAD = { l: 46, r: 14, t: 16, b: 26 }
const MAX_POINTS = 240
const LAVENDER = '#d9d6ee'

const clock = (ms: number) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

/** A line chart in the website's style: an ink line over a soft water-coloured fill, dashed guides, a ringed dot on
 * the latest reading, and marks on the highest and lowest. The line wipes in when the data changes, and touching the
 * chart reads off the value at that moment. Long series are thinned so a 24 hour chart stays cheap to draw. */
export default function LineChart({ points, unit, height = 230 }: Props) {
  const [width, setWidth] = useState(0)
  const [touch, setTouch] = useState<number | null>(null) // x position of a finger on the chart
  const wipe = useRef(new Animated.Value(0)).current

  const prepared = useMemo(() => {
    const clean = points.filter((p) => Number.isFinite(p.v))
    if (clean.length <= MAX_POINTS) return clean
    const step = clean.length / MAX_POINTS
    return Array.from({ length: MAX_POINTS }, (_, i) => clean[Math.floor(i * step)])
  }, [points])

  // wipe the line in from the left whenever a different series arrives
  const signature = `${prepared.length}:${prepared[0]?.t ?? ''}:${prepared[prepared.length - 1]?.t ?? ''}`
  useEffect(() => {
    wipe.setValue(0)
    Animated.timing(wipe, { toValue: 1, duration: 900, easing: Easing.bezier(0.3, 0.6, 0.2, 1), useNativeDriver: true }).start()
  }, [signature, wipe])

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
    const pad = (hi - lo) * 0.1
    lo -= pad
    hi += pad
    const w = width - PAD.l - PAD.r
    const h = height - PAD.t - PAD.b
    const sx = (x: number) => PAD.l + ((x - x0) / Math.max(1, x1 - x0)) * w
    const sy = (y: number) => PAD.t + (1 - (y - lo) / (hi - lo)) * h
    const pts = prepared.map((p, i) => [sx(xs[i]), sy(p.v)] as const)
    const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
    const area = `${line} L${pts[pts.length - 1][0].toFixed(1)} ${PAD.t + h} L${pts[0][0].toFixed(1)} ${PAD.t + h} Z`
    const iMax = ys.indexOf(Math.max(...ys))
    const iMin = ys.indexOf(Math.min(...ys))
    return { line, area, pts, xs, ys, lo, hi, x0, x1, h, w, iMax, iMin }
  }, [prepared, width, height])

  // the reading nearest to the finger
  const picked = useMemo(() => {
    if (touch === null || !chart) return null
    let best = 0
    for (let i = 1; i < chart.pts.length; i++) if (Math.abs(chart.pts[i][0] - touch) < Math.abs(chart.pts[best][0] - touch)) best = i
    return best
  }, [touch, chart])

  const grid = [0, 0.5, 1]
  const last = chart ? chart.pts.length - 1 : 0

  return (
    <View
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
      style={{ height }}
      onTouchStart={(e) => setTouch(e.nativeEvent.locationX)}
      onTouchMove={(e) => setTouch(e.nativeEvent.locationX)}
      onTouchEnd={() => setTouch(null)}
      onTouchCancel={() => setTouch(null)}
    >
      {chart ? (
        <>
          <Svg width={width} height={height}>
            <Defs>
              <LinearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
                <Stop offset="0" stopColor={LAVENDER} stopOpacity="0.95" />
                <Stop offset="1" stopColor={LAVENDER} stopOpacity="0.05" />
              </LinearGradient>
            </Defs>

            {grid.map((f) => {
              const y = PAD.t + f * chart.h
              const value = chart.hi - f * (chart.hi - chart.lo)
              return (
                <G key={f}>
                  <Line x1={PAD.l} x2={width - PAD.r} y1={y} y2={y} stroke={INK} strokeOpacity={0.16} strokeWidth={1} strokeDasharray="2 5" strokeLinecap="round" />
                  <SvgText x={PAD.l - 8} y={y + 4} fontFamily={F.cond} fontSize={11} letterSpacing={0.8} fill={MUTE} textAnchor="end">
                    {formatValue(value)}
                  </SvgText>
                </G>
              )
            })}

            <Path d={chart.area} fill="url(#fill)" />
            <Path d={chart.line} stroke={INK} strokeWidth={2.6} fill="none" strokeLinejoin="round" strokeLinecap="round" />

            {/* highest and lowest */}
            {[chart.iMax, chart.iMin].map((i, k) => (
              <Circle key={k} cx={chart.pts[i][0]} cy={chart.pts[i][1]} r={3.5} fill="#fff" stroke={INK} strokeWidth={1.8} />
            ))}

            {/* the latest reading: a ringed dot like a drop on the surface */}
            <Circle cx={chart.pts[last][0]} cy={chart.pts[last][1]} r={9} fill={INK} fillOpacity={0.12} />
            <Circle cx={chart.pts[last][0]} cy={chart.pts[last][1]} r={4.8} fill={INK} stroke="#fff" strokeWidth={2} />

            <SvgText x={PAD.l} y={height - 7} fontFamily={F.cond} fontSize={11} letterSpacing={1} fill={MUTE}>
              {clock(chart.x0)}
            </SvgText>
            <SvgText x={width - PAD.r} y={height - 7} fontFamily={F.cond} fontSize={11} letterSpacing={1} fill={MUTE} textAnchor="end">
              {clock(chart.x1)}
            </SvgText>

            {/* finger reading */}
            {picked !== null ? (
              <G>
                <Line x1={chart.pts[picked][0]} x2={chart.pts[picked][0]} y1={PAD.t} y2={PAD.t + chart.h} stroke={INK} strokeWidth={1.5} />
                <Circle cx={chart.pts[picked][0]} cy={chart.pts[picked][1]} r={5.5} fill="#fff" stroke={INK} strokeWidth={2.4} />
              </G>
            ) : null}
          </Svg>

          {/* the wipe: a white curtain that slides off to the right, drawing the line in */}
          <Animated.View
            pointerEvents="none"
            style={{
              position: 'absolute',
              left: PAD.l - 2,
              top: 0,
              width: chart.w + PAD.r + 4,
              height: height - PAD.b + 4,
              backgroundColor: '#fff',
              transform: [{ translateX: wipe.interpolate({ inputRange: [0, 1], outputRange: [0, chart.w + PAD.r + 6] }) }],
            }}
          />

          {picked !== null ? (
            <View
              pointerEvents="none"
              style={{
                position: 'absolute',
                top: 0,
                left: Math.min(Math.max(chart.pts[picked][0] - 52, PAD.l - 8), width - 112),
                width: 104,
                borderWidth: 2,
                borderColor: INK,
                borderRadius: 12,
                backgroundColor: '#fff',
                paddingVertical: 4,
                alignItems: 'center',
              }}
            >
              <Text style={{ fontFamily: F.it, fontSize: 18, lineHeight: 24, color: INK }}>{formatValue(chart.ys[picked])}</Text>
              <Text style={{ fontFamily: F.cond, fontSize: 11, letterSpacing: 1.2, color: MUTE }}>{clock(chart.xs[picked])}</Text>
            </View>
          ) : null}
        </>
      ) : (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ fontFamily: F.cond, letterSpacing: 1.8, color: MUTE, fontSize: 12.5 }}>
            {prepared.length < 2 ? 'NOT ENOUGH READINGS IN THIS RANGE' : ''}
          </Text>
        </View>
      )}
      <Text style={{ position: 'absolute', right: 2, top: -4, fontFamily: F.cond, fontSize: 11, letterSpacing: 1.6, color: MUTE }}>{unit.toUpperCase()}</Text>
    </View>
  )
}
