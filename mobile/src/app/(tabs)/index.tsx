import { useRouter } from 'expo-router'
import { useEffect, useRef, useState } from 'react'
import { Animated, Pressable, RefreshControl, ScrollView, useWindowDimensions, View } from 'react-native'
import { Text } from '../../ui/Text'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { api } from '../../lib/api'
import { F } from '../../lib/fonts'
import { ago } from '../../lib/sensors'
import type { Pump, PumpSensorHealth } from '../../lib/types'
import { useResource } from '../../lib/useResource'
import { Eyebrow, Mark, PillButton, Tag } from '../../ui/brand'
import { TopBar } from '../../ui/Profile'
import { PlusBackground, StaleBanner } from '../../ui/components'
import { colors, severityColor } from '../../ui/theme'
import { pauseClock } from '../../ui/landing/clock'
import { useWaterClock } from '../../ui/landing/useWaterClock'
import { Pipeline, type PipelineTarget } from '../../ui/landing/Pipeline'
import { FlowRail, Reveal, RiseWithSplash, ScrollContext, type ScrollInfo } from '../../ui/landing/scroll'
import { Surface } from '../../ui/landing/Surface'
import { ArchitectureHead, ArchitectureLayer, Components, Impact, LAYERS, Output, Problem, Team } from '../../ui/landing/Sections'
import { WaterWord } from '../../ui/landing/WaterWord'

// The home screen follows the website's landing page: the same eyebrow, italic title with a water-filled word, pill
// buttons, animated pipeline drawing, water surface with the reading ticker, and a rail that fills as you scroll.
// The numbers are live; only the sample feed in the water surface is illustrative, and it says so.

const INK = '#0b0b0b'
const WORST = { critical: 3, warning: 2, info: 1, ok: 0 } as const

function worst(h: PumpSensorHealth | undefined) {
  if (!h) return 'ok' as const
  return h.sensors.reduce<'ok' | 'info' | 'warning' | 'critical'>((w, s) => (WORST[s.status] > WORST[w] ? s.status : w), 'ok')
}

function PumpCard({ pump }: { pump: Pump }) {
  const router = useRouter()
  const health = useResource(() => api.sensors(pump.id), `sensors:${pump.id}`)
  const h = health.data
  const status = worst(h)
  const bad = h?.sensors.filter((s) => s.status !== 'ok') ?? []
  return (
    <Pressable
      onPress={() => router.push({ pathname: '/pump/[id]', params: { id: pump.id } })}
      accessibilityRole="button"
      style={({ pressed }) => ({
        backgroundColor: '#fff',
        borderWidth: 2,
        borderColor: INK,
        borderRadius: 18,
        padding: 16,
        gap: 8,
        opacity: pressed ? 0.75 : 1,
      })}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
        <View style={{ width: 12, height: 12, borderRadius: 6, backgroundColor: severityColor(status) }} />
        <Text style={{ flex: 1, fontFamily: F.it, fontSize: 24, color: INK }} numberOfLines={1}>
          {pump.name}
        </Text>
        <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 1.6, color: '#5c5c5a' }}>{pump.pump_id.toUpperCase()}</Text>
      </View>
      {pump.site ? <Text style={{ fontFamily: F.cond, fontSize: 12.5, letterSpacing: 1.6, color: '#5c5c5a' }}>{pump.site.toUpperCase()}</Text> : null}
      <Text style={{ fontFamily: F.sans, fontSize: 15, lineHeight: 22, color: '#2b2b2a' }}>
        {!h
          ? health.error
            ? 'Could not load sensors.'
            : 'Loading sensors…'
          : bad.length === 0
            ? `All ${h.sensors.length} sensors working.`
            : `${bad.length} of ${h.sensors.length} sensors need attention: ${bad.map((s) => s.label).join(', ')}.`}
      </Text>
      {h && !h.engine.alive ? (
        <Text style={{ fontFamily: F.sans, color: colors.bad, fontSize: 13 }}>
          The alert engine is not reporting{h.engine.last_beat_at ? ` (last ${ago(h.engine.last_beat_at)})` : ''}.
        </Text>
      ) : null}
    </Pressable>
  )
}

export default function Home() {
  const router = useRouter()
  const { width, height } = useWindowDimensions()
  const insets = useSafeAreaInsets()
  const pumps = useResource(() => api.pumps(), 'pumps')
  const summary = useResource(() => api.summary(), 'summary')
  const list = (pumps.data ?? []).filter((p) => p.is_active)
  const s = summary.data
  const open = s ? s.critical + s.warning + s.info : 0

  useWaterClock() // the drawn animations only run while this screen is showing

  // Scroll position drives the rail and the reveals.
  const scrollY = useRef(new Animated.Value(0)).current
  const offset = useRef({ current: 0 }).current
  const listeners = useRef(new Set<(y: number) => void>()).current
  const scroller = useRef<{ scrollTo: (o: { y: number; animated: boolean }) => void } | null>(null)
  const ys = useRef<Record<string, number>>({}).current
  const [component, setComponent] = useState('a1')
  const mark = (k: string) => (y: number) => {
    ys[k] = y
  }
  const jump = (k: string) => scroller.current?.scrollTo({ y: Math.max((ys[k] ?? 0) - 12, 0), animated: true })
  const openComponent = (id: string) => {
    setComponent(id)
    jump('components')
  }
  const [maxScroll, setMaxScroll] = useState(0)
  const [content, setContent] = useState(0)
  const [view, setView] = useState(height)
  useEffect(() => setMaxScroll(Math.max(content - view, 0)), [content, view])
  const info: ScrollInfo = {
    scrollY,
    offset,
    viewH: view,
    subscribe: (fn) => {
      listeners.add(fn)
      return () => {
        listeners.delete(fn)
      }
    },
  }

  const state: 'ok' | 'watch' | 'act' = s && s.critical > 0 ? 'act' : s && (s.warning > 0 || s.info > 0) ? 'watch' : 'ok'
  const pad = 20
  const inner = width - pad * 2
  const titleSize = Math.max(56, Math.min(84, width * 0.2))

  const go = (t: PipelineTarget) => {
    if (t === 'mechanical' || t === 'water') router.navigate('/charts' as never)
    else if (t === 'fusion' || t === 'output') router.navigate('/alerts' as never)
  }

  return (
    <View style={{ flex: 1, backgroundColor: '#fff' }}>
      <PlusBackground />
      <ScrollContext.Provider value={info}>
        <Animated.ScrollView
          ref={scroller as never}
          scrollEventThrottle={50}
          onScroll={Animated.event([{ nativeEvent: { contentOffset: { y: scrollY } } }], {
            useNativeDriver: true, // the rail follows the scroll on the native thread
            listener: (e: unknown) => {
              const y = (e as { nativeEvent: { contentOffset: { y: number } } }).nativeEvent.contentOffset.y
              offset.current = y
              pauseClock(220) // hold the drawn animations still while scrolling
              listeners.forEach((fn) => fn(y))
            },
          })}
          onContentSizeChange={(_, h) => setContent(h)}
          onLayout={(e) => setView(e.nativeEvent.layout.height)}
          refreshControl={
            <RefreshControl
              refreshing={pumps.refreshing}
              onRefresh={() => {
                pumps.refresh()
                summary.refresh()
              }}
            />
          }
          contentContainerStyle={{ paddingTop: insets.top + 14, paddingBottom: 0 }}
        >
          {/* brand */}
          <RiseWithSplash order={0} style={{ paddingHorizontal: pad }}>
            <TopBar />
          </RiseWithSplash>

          {/* hero */}
          <View style={{ paddingHorizontal: pad, paddingTop: 28, gap: 22 }}>
            <RiseWithSplash order={1} style={{ gap: 14 }}>
              <StaleBanner resource={pumps} />
              <Eyebrow>{`IoT early warning · ${list.length} ${list.length === 1 ? 'pump' : 'pumps'} watched`}</Eyebrow>
              <View>
                <Text style={{ fontFamily: F.it, fontSize: titleSize, lineHeight: titleSize * 1.2, marginBottom: -titleSize * 0.14, paddingRight: 8, color: INK, letterSpacing: -1 }}>Warning</Text>
                <Text style={{ fontFamily: F.it, fontSize: titleSize, lineHeight: titleSize * 1.2, marginBottom: -titleSize * 0.14, paddingRight: 8, color: INK, letterSpacing: -1 }}>before</Text>
                <WaterWord text="wear." size={titleSize} />
              </View>
            </RiseWithSplash>

            <RiseWithSplash order={2} style={{ gap: 16 }}>
              <Text style={{ fontFamily: F.sans, fontSize: 17, lineHeight: 26, color: '#2b2b2a' }}>
                Pumps don’t fail without warning — the warning just isn’t heard. CadenceGuard listens to the rhythm of every pump and tells you what will fail, why, and when.
              </Text>
              <Tag dot={state === 'act' ? colors.bad : state === 'watch' ? colors.warn : colors.good}>
                {!s ? 'Listening…' : state === 'act' ? `${s.critical} critical ${s.critical === 1 ? 'alert' : 'alerts'}` : state === 'watch' ? `${open} open ${open === 1 ? 'alert' : 'alerts'}` : 'All clear · nothing open'}
              </Tag>
            </RiseWithSplash>

            <RiseWithSplash order={3} style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
              <PillButton solid title="Open alerts" onPress={() => router.navigate('/alerts' as never)} />
              <PillButton title="See charts" onPress={() => router.navigate('/charts' as never)} />
            </RiseWithSplash>

            <RiseWithSplash
              order={4}
              style={{ flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 1, borderTopColor: 'rgba(11,11,11,0.14)', paddingTop: 16 }}
            >
              {(['critical', 'warning', 'info'] as const).map((k) => (
                <View key={k} style={{ flex: 1 }}>
                  <Text style={{ fontFamily: F.cond, fontSize: 12, letterSpacing: 2.2, color: '#5c5c5a' }}>{k.toUpperCase()}</Text>
                  <Text style={{ fontFamily: F.it, fontSize: 40, lineHeight: 52, color: k === 'critical' && (s?.critical ?? 0) > 0 ? colors.bad : INK }}>{s ? s[k] : '–'}</Text>
                </View>
              ))}
            </RiseWithSplash>
          </View>

          {/* pipeline */}
          <RiseWithSplash order={5} style={{ paddingHorizontal: pad, marginTop: 34, alignItems: 'center' }}>
            <Pipeline
              width={inner}
              info={{ alerts: open, pumps: list.length, state, pumpName: list[0]?.name ?? 'Dashboard' }}
              onSelect={go}
            />
            <Text style={{ marginTop: 6, fontFamily: F.cond, fontSize: 12, letterSpacing: 2, color: '#5c5c5a', textAlign: 'center' }}>TAP A STAGE TO OPEN IT</Text>
          </RiseWithSplash>

          {/* water surface and the reading ticker */}
          <RiseWithSplash order={6} style={{ marginTop: 28 }}>
            <Surface width={width} />
          </RiseWithSplash>

          {/* jump links to the sections below, like the website's menu */}
          <RiseWithSplash order={7} style={{ paddingTop: 18 }}>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8, paddingHorizontal: pad }}>
              {(
                [
                  ['pumps', 'Pumps'],
                  ['problem', 'Problem'],
                  ['components', 'Components'],
                  ['architecture', 'Architecture'],
                  ['dashboard', 'Dashboard'],
                  ['impact', 'Impact'],
                  ['team', 'Team'],
                ] as const
              ).map(([k, label]) => (
                <Pressable
                  key={k}
                  onPress={() => jump(k)}
                  style={({ pressed }) => ({ borderWidth: 1.5, borderColor: INK, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 6, backgroundColor: '#fff', opacity: pressed ? 0.6 : 1 })}
                >
                  <Text style={{ fontFamily: F.cond, fontSize: 12.5, letterSpacing: 1.8, color: INK }}>{label.toUpperCase()}</Text>
                </Pressable>
              ))}
            </ScrollView>
          </RiseWithSplash>

          {/* pumps */}
          <Reveal onY={mark('pumps')} style={{ paddingHorizontal: pad, paddingTop: 36, gap: 10 }}>
            <Eyebrow>Pumps</Eyebrow>
            <Text style={{ fontFamily: F.it, fontSize: 38, lineHeight: 48, color: INK }}>Every pump, listening.</Text>
          </Reveal>
          {pumps.error && !pumps.data ? (
            <Reveal style={{ paddingHorizontal: pad, paddingTop: 14 }}>
              <Text style={{ fontFamily: F.sans, color: colors.badInk }}>{pumps.error}</Text>
              <View style={{ height: 10 }} />
              <PillButton title="Try again" onPress={pumps.refresh} />
            </Reveal>
          ) : null}
          {!pumps.loading && list.length === 0 && !pumps.error ? (
            <Reveal style={{ paddingHorizontal: pad, paddingTop: 14 }}>
              <Text style={{ fontFamily: F.sans, fontSize: 15, color: '#5c5c5a' }}>No active pumps yet. An administrator can register them on the website.</Text>
            </Reveal>
          ) : null}
          {list.map((p) => (
            <Reveal key={p.id} style={{ paddingHorizontal: pad, paddingTop: 14 }}>
              <PumpCard pump={p} />
            </Reveal>
          ))}

          {/* the rest of the website's landing page */}
          <Reveal onY={mark('problem')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <Problem />
          </Reveal>
          <Reveal onY={mark('components')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <Components active={component} onChange={setComponent} width={inner} />
          </Reveal>
          <Reveal onY={mark('architecture')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <ArchitectureHead />
          </Reveal>
          {LAYERS.map((layer, i) => (
            <Reveal key={layer[1]} style={{ paddingHorizontal: pad, paddingTop: 18 }}>
              <ArchitectureLayer layer={layer} last={i === LAYERS.length - 1} />
            </Reveal>
          ))}
          <Reveal onY={mark('dashboard')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <Output width={width - pad * 2} />
          </Reveal>
          <Reveal onY={mark('impact')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <Impact width={inner} />
          </Reveal>
          <Reveal onY={mark('team')} style={{ paddingHorizontal: pad, paddingTop: 64 }}>
            <Team onSelect={openComponent} />
          </Reveal>

          {/* footer */}
          <Reveal style={{ paddingHorizontal: pad, paddingTop: 48, paddingBottom: 36, flexDirection: 'row', alignItems: 'center', gap: 14 }}>
            <Mark size={52} />
            <View>
              <Text style={{ fontFamily: F.it, fontSize: 26, color: INK }}>CadenceGuard</Text>
              <Text style={{ fontFamily: F.cond, fontSize: 12.5, letterSpacing: 2.2, color: '#5c5c5a' }}>WARNING BEFORE WEAR</Text>
            </View>
          </Reveal>
        </Animated.ScrollView>
      </ScrollContext.Provider>
      <FlowRail scrollY={scrollY} maxScroll={maxScroll} />
    </View>
  )
}
