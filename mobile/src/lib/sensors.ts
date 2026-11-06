/**
 * The nine sensors and the one field each is shown by (live value and chart). The server's sensor registry
 * (backend/app/platform_services/alerts/sensors.py) decides health; this only decides what to display.
 */
export interface SensorView {
  key: string
  label: string
  measurement: 'mech' | 'water'
  field: string
  unit: string
  /** Derived series the server computes (vibration), not a raw field. */
  derived?: boolean
}

export const SENSOR_VIEWS: SensorView[] = [
  { key: 'accelerometer', label: 'Vibration', measurement: 'mech', field: 'vibration', unit: 'g', derived: true },
  { key: 'current', label: 'Motor current', measurement: 'mech', field: 'current_rms_raw', unit: 'counts' },
  { key: 'ae', label: 'Acoustic emission', measurement: 'mech', field: 'ae_cps', unit: 'counts/s' },
  { key: 'mic', label: 'Microphone', measurement: 'mech', field: 'mic_spectral_centroid_hz', unit: 'Hz' },
  { key: 'temperature', label: 'Temperature', measurement: 'mech', field: 'temp_c', unit: '°C' },
  { key: 'ph', label: 'pH', measurement: 'water', field: 'ph', unit: 'pH' },
  { key: 'turbidity', label: 'Turbidity', measurement: 'water', field: 'turbidity_ntu', unit: 'NTU' },
  { key: 'tds', label: 'TDS', measurement: 'water', field: 'tds_raw', unit: 'counts' },
  { key: 'flow', label: 'Flow', measurement: 'water', field: 'flow_pulses', unit: 'pulses' },
]

export const RANGES = [
  { key: '-15m', label: '15 min' },
  { key: '-1h', label: '1 h' },
  { key: '-6h', label: '6 h' },
  { key: '-24h', label: '24 h' },
] as const

export function formatValue(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '–'
  const a = Math.abs(v)
  if (a >= 1000) return v.toLocaleString(undefined, { maximumFractionDigits: 0 })
  if (a >= 100) return v.toFixed(0)
  if (a >= 10) return v.toFixed(1)
  return v.toFixed(2)
}

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return ''
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86_400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86_400)} d ago`
}

export function agoMs(ms: number): string {
  return ago(new Date(ms).toISOString())
}
