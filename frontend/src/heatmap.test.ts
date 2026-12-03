import { describe, expect, it } from 'vitest'
import { formatDuration, nextFullHour } from './format'
import { frameToRgba } from './heatmap'
import { LEVEL_STYLE, levelFromChar } from './risk'

describe('heatmap frame decoding', () => {
  it('maps level chars to colours and leaves the outside transparent', () => {
    const px = frameToRgba('.04?', 2, 2)
    expect(Array.from(px.slice(0, 4))).toEqual([0, 0, 0, 0])
    expect(Array.from(px.slice(4, 7))).toEqual(LEVEL_STYLE.low.rgb)
    expect(Array.from(px.slice(8, 11))).toEqual(LEVEL_STYLE.no_travel.rgb)
    expect(Array.from(px.slice(12, 15))).toEqual(LEVEL_STYLE.unknown.rgb)
    expect(px[7]).toBeLessThan(px[11]) // Low is fainter than No Travel
  })

  it('decodes every API level char', () => {
    expect(['0', '1', '2', '3', '4', '?', '.'].map(levelFromChar)).toEqual([
      'low',
      'moderate',
      'high',
      'severe',
      'no_travel',
      'unknown',
      null,
    ])
  })
})

describe('formatting', () => {
  it('formats durations', () => {
    expect(formatDuration(14.29 * 3600)).toBe('14 h 17 min')
    expect(formatDuration(45 * 60)).toBe('45 min')
  })
  it('rounds the default departure up to the next full hour', () => {
    expect(nextFullHour(new Date(2026, 11, 3, 9, 41))).toBe('2026-12-03T10:00')
    expect(nextFullHour(new Date(2026, 11, 31, 23, 5))).toBe('2027-01-01T00:00')
  })
})
