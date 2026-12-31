import { expect, it } from 'vitest'
import { countLaws, formatDate, formatMonth } from './format'

it('uses the Israeli calendar day', () => {
  // 22:30 UTC on 31 July is already 1 August in Israel.
  expect(formatMonth('2026-07-31T22:30:00Z')).toBe('אוגוסט 2026')
  expect(formatDate('2026-07-31T22:30:00Z')).toMatch(/^1 /)
  // The same in winter, when the difference is two hours.
  expect(formatMonth('2025-12-31T21:30:00Z')).toBe('דצמבר 2025')
  expect(formatMonth('2025-12-31T22:30:00Z')).toBe('ינואר 2026')
  expect(formatMonth(null)).toBe('עוד בלי תאריך פרסום')
})

it('counts laws in Hebrew', () => {
  expect(countLaws(1)).toBe('חוק אחד')
  expect(countLaws(0)).toBe('0 חוקים')
  expect(countLaws(1234)).toBe('1,234 חוקים')
})
