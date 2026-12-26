import { expect, it } from 'vitest'
// @ts-expect-error: a plain JavaScript file
import tailwind from '../../tailwind.config.js'
import { BASIC_LAW, CHOSEN, DIRECTIONS, directionsOf, ENDINGS, GROUND, OFFICIAL, tint, TOPICS } from './labels'

const INK = '#1B1A17'
const light = (colour: string) =>
  [1, 3, 5].map((at) => parseInt(colour.slice(at, at + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0)
const contrast = (a: string, b: string) => {
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y)
  return (high + 0.05) / (low + 0.05)
}

it('gives every tag and label a name and a colour of its own', () => {
  // One that two axes share counts once.
  const all = [...new Set([...Object.values(TOPICS), ...Object.values(ENDINGS), ...Object.values(OFFICIAL), ...Object.values(DIRECTIONS).flat()])]
  expect(all.every(({ name, colour }) => name && /^#[0-9A-F]{6}$/.test(colour))).toBe(true)
  const { match, clash, gold } = tailwind.theme.extend.colors
  expect(gold.DEFAULT).toBe(BASIC_LAW)
  // The verdicts too, so no tag can be read as one.
  const colours = [...all.map((l) => l.colour), BASIC_LAW, match.DEFAULT, clash.DEFAULT]
  expect(new Set(colours).size).toBe(colours.length)
  expect(new Set(all.map((l) => l.name)).size).toBe(all.length)
})

it('keeps the names easy to read', () => {
  for (const { colour } of Object.values(TOPICS)) for (const share of [GROUND, CHOSEN]) expect(contrast(INK, tint(colour, share))).toBeGreaterThan(7)
  for (const { colour } of [...Object.values(ENDINGS), ...Object.values(DIRECTIONS).flat()]) expect(contrast('#FFFFFF', colour)).toBeGreaterThan(4.5)
  expect(contrast(INK, BASIC_LAW)).toBeGreaterThan(7)
})

it('puts the strongest direction first, and leaves out an axis it does not know', () => {
  const names = directionsOf([{ axis: 'judiciary', direction: 1 }, { axis: 'economy', direction: -2 }, { axis: 'x', direction: 2 }]).map((l) => l.name)
  expect(names).toEqual(['סוציאליסטי', 'כוח לנבחרים'])
})
