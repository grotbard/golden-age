import { VERDICTS } from '../components/VerdictBadge'
// @ts-expect-error: the tests run in Node, the site doesn't
import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
// @ts-expect-error: a plain JavaScript file
import tailwind from '../../tailwind.config.js'
import { AREAS, BASIC_LAW, CHOSEN, DIRECTIONS, directionsOf, ENDINGS, inWords, scoreOf, GROUND, OFFICIAL, tint, toneOf, TOPICS } from './labels'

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

/** How far two colours look apart (CIEDE2000), as most people see them or with red-green blindness. */
const EYES = {
  most: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
}
type Lab = [number, number, number]
function lab(colour: string, eyes: keyof typeof EYES): Lab {
  const linear = [1, 3, 5].map((at) => parseInt(colour.slice(at, at + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  const [r, g, b] = EYES[eyes].map((row) => Math.min(1, Math.max(0, row.reduce((sum, share, i) => sum + share * linear[i], 0))))
  const f = (t: number) => (t > 216 / 24389 ? Math.cbrt(t) : ((24389 / 27) * t + 16) / 116)
  const x = f((0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047), y = f(0.2126729 * r + 0.7151522 * g + 0.072175 * b)
  return [116 * y - 16, 500 * (x - y), 200 * (y - f((0.0193339 * r + 0.119192 * g + 0.9503041 * b) / 1.08883))]
}
function apart([l1, a1, b1]: Lab, [l2, a2, b2]: Lab): number {
  const cos = (degrees: number) => Math.cos((degrees * Math.PI) / 180), sin = (degrees: number) => Math.sin((degrees * Math.PI) / 180)
  const seven = (c: number) => Math.sqrt(c ** 7 / (c ** 7 + 25 ** 7))
  const grey = 1.5 - seven((Math.hypot(a1, b1) + Math.hypot(a2, b2)) / 2) / 2
  const [c1, c2] = [Math.hypot(a1 * grey, b1), Math.hypot(a2 * grey, b2)]
  const hue = (a: number, b: number) => ((Math.atan2(b, a * grey) * 180) / Math.PI + 360) % 360
  const [h1, h2] = [hue(a1, b1), hue(a2, b2)]
  const turn = ((h2 - h1 + 540) % 360) - 180
  const l = (l1 + l2) / 2, c = (c1 + c2) / 2, h = (h1 + turn / 2 + 360) % 360
  const t = 1 - 0.17 * cos(h - 30) + 0.24 * cos(2 * h) + 0.32 * cos(3 * h + 6) - 0.2 * cos(4 * h - 63)
  const dl = (l2 - l1) / (1 + (0.015 * (l - 50) ** 2) / Math.sqrt(20 + (l - 50) ** 2))
  const dc = (c2 - c1) / (1 + 0.045 * c), dh = (2 * Math.sqrt(c1 * c2) * sin(turn / 2)) / (1 + 0.015 * c * t)
  return Math.sqrt(dl ** 2 + dc ** 2 + dh ** 2 - 2 * seven(c) * sin(60 * Math.exp(-(((h - 275) / 25) ** 2))) * dc * dh)
}

it('keeps our own topic apart from the other topics on their pale grounds, and from every other label', () => {
  // Two pairs that were published with the formula.
  expect(apart([50, 2.6772, -79.7751], [50, 0, -82.7485])).toBeCloseTo(2.0425, 4)
  expect(apart([50, 2.5, 0], [73, 25, -18])).toBeCloseTo(27.1492, 4)
  const { women, ...others } = TOPICS
  const labels = [...Object.values(ENDINGS), ...Object.values(OFFICIAL), ...Object.values(DIRECTIONS).flat()].map((l) => l.colour).concat(BASIC_LAW)
  // For most people as far as the two closest of the others. The others are only 0.5 apart for some of the colour-blind.
  for (const [eyes, ground, chosen, label] of [['most', 7.6, 11, 20], ['protan', 3.9, 7.5, 7], ['deutan', 3.9, 7.5, 7]] as const) {
    const closest = (mine: string, theirs: string[]) => Math.min(...theirs.map((c) => apart(lab(mine, eyes), lab(c, eyes))))
    for (const [share, least] of [[GROUND, ground], [CHOSEN, chosen]] as const) {
      expect(closest(tint(women.colour, share), Object.values(others).map((o) => tint(o.colour, share)))).toBeGreaterThan(least)
    }
    expect(closest(women.colour, labels)).toBeGreaterThan(label)
  }
})

it('colours a score by its side and strength, and keeps its words easy to read', () => {
  const tones = [-1, -0.5, 0, 0.5, 1].map(toneOf)
  expect(tones.map((t) => t.border)).toEqual(['#C8102E', '#C8102E', '#56534C', '#154DE9', '#154DE9'])
  expect(tones.map((t) => t.text)).toEqual(['#FFFFFF', INK, INK, INK, '#FFFFFF'])
  expect([tones[0].ground, tones[4].ground]).toEqual(['#C8102E', '#154DE9'])
  for (const { ground, text } of tones) expect(contrast(text, ground)).toBeGreaterThan(4.5)
  // The two strengths of a side, and all five, are told apart at a glance.
  for (const eyes of ['most', 'protan', 'deutan'] as const) {
    for (const [i, one] of tones.entries()) for (const other of tones.slice(i + 1)) expect(apart(lab(one.ground, eyes), lab(other.ground, eyes))).toBeGreaterThan(10)
  }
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
      expect(tags.map((t) => t.name)).toEqual(['שוויון בגיוס', 'הסדר מיוחד ללומדי תורה'])
      expect(tags.map((t) => t.colour)).not.toContain('#C8102E')
    } else {
      expect(tags).toEqual([{ name: `${AREAS[axis]}: שמאל`, colour: '#C8102E' }, { name: `${AREAS[axis]}: ימין`, colour: '#154DE9' }])
    }
  }
})

it('says the score of one area in words and as half of the direction', () => {
  const said = ([-2, -1, 1, 2]).map((direction) => inWords({ axis: 'economy', direction }).replace(/[\u2066\u2069]/g, ''))
  expect(said).toEqual(['שמאל, באופן ברור (−1)', 'שמאל, במידה מוגבלת (−0.5)', 'ימין, במידה מוגבלת (+0.5)', 'ימין, באופן ברור (+1)'])
  expect(scoreOf({ axis: 'conscription', direction: 2 })).toBeNull()
  expect(inWords({ axis: 'conscription', direction: -2 })).toBe('באופן ברור')
})

it('shows a verdict in black and white only, with an arrow and words', () => {
  for (const { className, icon, label } of Object.values(VERDICTS)) {
    expect(className).toMatch(/^(!?(bg|text|border)-(ink|white|wash) ?)+$/)
    expect(icon && label).toBeTruthy()
  }
})
