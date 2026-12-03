import type { CheckpointLevel, LevelKey } from './types'

export const LEVELS: LevelKey[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

interface LevelStyle {
  label: string
  color: string // fill / line colour
  text: string // readable text colour on top of `color` (WCAG AA)
  rgb: [number, number, number]
  heatAlpha: number // opacity in the heatmap (Low stays faint so the base map shows through)
}

export const LEVEL_STYLE: Record<CheckpointLevel, LevelStyle> = {
  low: { label: 'Low', color: '#2e7d32', text: '#ffffff', rgb: [46, 125, 50], heatAlpha: 0.18 },
  moderate: { label: 'Moderate', color: '#f9a825', text: '#1a1a1a', rgb: [249, 168, 37], heatAlpha: 0.5 },
  high: { label: 'High', color: '#ef6c00', text: '#1a1a1a', rgb: [239, 108, 0], heatAlpha: 0.62 },
  severe: { label: 'Severe', color: '#c62828', text: '#ffffff', rgb: [198, 40, 40], heatAlpha: 0.72 },
  no_travel: { label: 'No Travel', color: '#6a1b9a', text: '#ffffff', rgb: [106, 27, 154], heatAlpha: 0.8 },
  unknown: { label: 'No forecast', color: '#757575', text: '#ffffff', rgb: [117, 117, 117], heatAlpha: 0.35 },
}

/** Heatmap encoding from the API: '0'-'4' = level, '?' = no forecast, '.' = outside corridor. */
export function levelFromChar(ch: string): CheckpointLevel | null {
  if (ch === '.') return null
  if (ch === '?') return 'unknown'
  return LEVELS[Number(ch)] ?? null
}
