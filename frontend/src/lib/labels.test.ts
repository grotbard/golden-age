import { VERDICTS } from '../components/VerdictBadge'
// @ts-expect-error: the tests run in Node, the site doesn't
import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
// @ts-expect-error: a plain JavaScript file
import tailwind from '../../tailwind.config.js'
import { AREAS, BASIC_LAW, CHOSEN, DIRECTIONS, directionsOf, ENDINGS, inWords, scoreOf, GROUND, OFFICIAL, tint, TOPICS } from './labels'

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
  const directions = Object.values(DIRECTIONS).flat()
  const all = [...Object.values(TOPICS), ...Object.values(ENDINGS), ...Object.values(OFFICIAL), ...directions]
  expect(all.every(({ name, colour }) => name && /^#[0-9A-F]{6}$/.test(colour))).toBe(true)
  const { gold } = tailwind.theme.extend.colors
  expect(gold.DEFAULT).toBe(BASIC_LAW)
  // Left is one colour in every area, and so is right.
  const colours = [...new Set(directions.map((l) => l.colour)), ...all.filter((l) => !directions.includes(l)).map((l) => l.colour), BASIC_LAW]
  expect(new Set(colours).size).toBe(colours.length)
  expect(new Set(all.map((l) => l.name)).size).toBe(all.length)
})

it('keeps the names easy to read', () => {
  for (const { colour } of Object.values(TOPICS)) for (const share of [GROUND, CHOSEN]) expect(contrast(INK, tint(colour, share))).toBeGreaterThan(7)
  for (const { colour } of [...Object.values(ENDINGS), ...Object.values(DIRECTIONS).flat()]) expect(contrast('#FFFFFF', colour)).toBeGreaterThan(4.5)
  expect(contrast(INK, BASIC_LAW)).toBeGreaterThan(7)
})

it('puts the strongest direction first, and leaves out an axis it does not know', () => {
  const names = directionsOf([{ axis: 'judiciary', direction: 1 }, { axis: 'economy', direction: -2 }, { axis: 'x', direction: 2 }]).map((l) => l.label.name)
  expect(names).toEqual(['כלכלה: שמאל', 'מערכת המשפט: ימין'])
})

it('has a tag for both ends of every axis of the server, and a side for all but one', () => {
  const server = readFileSync('../backend/app/axes.py', 'utf8')
  const keys = [...server.matchAll(/^    Axis\("(\w+)"/gm)].map((m) => m[1])
  expect(keys).toHaveLength(10)
  expect(Object.keys(DIRECTIONS).sort()).toEqual([...keys].sort())
  for (const axis of keys) {
    const tags = [-1, 1].map((direction) => directionsOf([{ axis, direction }])[0].label)
    if (axis === 'conscription') {
      expect(tags.map((t) => t.name)).toEqual(['שוויון בגיוס', 'דחייה או פטור ללומדי תורה'])
      expect(tags.map((t) => t.colour)).not.toContain('#C8102E')
    } else {
      expect(tags).toEqual([{ name: `${AREAS[axis]}: שמאל`, colour: '#C8102E' }, { name: `${AREAS[axis]}: ימין`, colour: '#154DE9' }])
    }
  }
})

it('says the score of one area in words and as half of the direction', () => {
  const said = ([-2, -1, 1, 2]).map((direction) => inWords({ axis: 'economy', direction }).replace(/[\u2066\u2069]/g, ''))
  expect(said).toEqual(['שמאל, באופן ברור (−1)', 'שמאל, במידה מוגבלת (−0.5)', 'ימין, במידה מוגבלת (0.5)', 'ימין, באופן ברור (1)'])
  expect(scoreOf({ axis: 'conscription', direction: 2 })).toBeNull()
  expect(inWords({ axis: 'conscription', direction: -2 })).toBe('שוויון בגיוס, באופן ברור')
})

it('shows a verdict in black and white only, with an arrow and words', () => {
  for (const { className, icon, label } of Object.values(VERDICTS)) {
    expect(className).toMatch(/^(!?(bg|text|border)-(ink|white|wash) ?)+$/)
    expect(icon && label).toBeTruthy()
  }
})
