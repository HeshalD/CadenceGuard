import type { Severity, SensorStatus } from '../lib/types'

/** Black and white with a lavender plus pattern, like the website. */
export const colors = {
  ink: '#0b0b0b',
  ink2: '#3d3c39',
  mute: '#6b6a66',
  line: '#e4e3df',
  soft: '#f6f6f4',
  white: '#ffffff',
  plus: '#d9d6ee',
  good: '#1f9d3a',
  goodBg: '#e9f7e9',
  warn: '#e0a100',
  warnBg: '#fff5dc',
  warnInk: '#8a5a00',
  bad: '#d03b3b',
  badBg: '#fdeaea',
  badInk: '#8f1f1f',
  info: '#8a8a85',
}

export const radius = { s: 8, m: 12, l: 16 }

export function severityColor(s: Severity | SensorStatus): string {
  return s === 'critical' ? colors.bad : s === 'warning' ? colors.warn : s === 'info' ? colors.info : colors.good
}

export function severityBg(s: Severity): string {
  return s === 'critical' ? colors.badBg : s === 'warning' ? colors.warnBg : colors.soft
}

export function severityInk(s: Severity): string {
  return s === 'critical' ? colors.badInk : s === 'warning' ? colors.warnInk : colors.ink2
}
