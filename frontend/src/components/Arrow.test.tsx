import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { AREAS, inWords, LEFT, RIGHT, scoreOf } from '../lib/labels'
import { SCORES } from '../lib/score'
import { Arrow } from './Arrow'

const draw = (mark: number | 'tie') => renderToStaticMarkup(<div dir="rtl"><Arrow mark={mark} /></div>)
/** Where each line of a drawing starts, where it ends, and where the back of its head is. */
const lines = (html: string) => [...html.matchAll(/stroke="(#\w+)" d="M(\S+) 5H(\S+)M(\S+) 1L(\S+) 5L(\S+) 9"/g)]
  .map(([, colour, ...at]) => { const [tail, tip, back, head] = at.map(Number); return { colour, tail, tip, back, head } })

it('is as long as its score, and always as high', () => {
  const size = (mark: number | 'tie') => /width="(\d+)" height="(\d+)"/.exec(draw(mark))!.slice(1).map(Number)
  expect([...SCORES, 'tie' as const].map(size)).toEqual([[24, 10], [12, 10], [6, 10], [12, 10], [24, 10], [24, 10]])
})

it('points to the left of the screen below 0 and to the right above it, in a page that reads from right to left', () => {
  for (const mark of [-1, -0.5, 0.5, 1]) {
    const [{ colour, tail, tip, back, head }, ...more] = lines(draw(mark))
    expect(more).toEqual([])
    expect(Math.sign(tip - tail)).toBe(Math.sign(mark))
    // The head opens away from its tip.
    expect(head).toBe(tip)
    expect(Math.sign(tip - back)).toBe(Math.sign(mark))
    expect(colour).toBe(mark < 0 ? LEFT.colour : RIGHT.colour)
  }
  expect([LEFT.colour, RIGHT.colour]).toEqual(['#C8102E', '#154DE9'])
})

it('has a head at each end for a tie, the left one on the left, and no head without a direction', () => {
  const [left, right] = lines(draw('tie'))
  expect([left.colour, right.colour]).toEqual([LEFT.colour, RIGHT.colour])
  expect(left.tip).toBeLessThan(left.tail)
  expect(left.tail).toBe(right.tail)
  expect(right.tip).toBeGreaterThan(right.tail)
  expect(lines(draw(0))).toEqual([])
  expect(draw(0)).toContain('<circle')
})

it('is never turned round by a style, whichever way the page reads', () => {
  for (const mark of [...SCORES, 'tie' as const]) expect(draw(mark)).not.toMatch(/transform|scale|rotate|rtl:|ltr:/)
})

it('has a name for screen readers only', () => {
  const names = [...SCORES, 'tie' as const].map((mark) => /aria-label="([^"]+)"/.exec(draw(mark))![1])
  expect(names).toEqual(['שמאל, 1', 'שמאל, 0.5', 'לא מצאנו כיוון', 'ימין, 0.5', 'ימין, 1', 'גם ימין וגם שמאל'])
  for (const mark of SCORES) expect(draw(mark)).not.toMatch(/title/)
  expect(draw(1).replace(/<[^>]+>/g, '')).toBe('')
})

it('takes the score of an area from half of its direction, and none about conscription', () => {
  expect(Object.keys(AREAS).map((axis) => scoreOf({ axis, direction: -1 }))).toEqual(Object.keys(AREAS).map(() => -0.5))
  expect(scoreOf({ axis: 'conscription', direction: 2 })).toBeNull()
  expect([-2, -1, 1, 2].map((direction) => inWords({ direction }))).toEqual(['באופן ברור', 'במידה מוגבלת', 'במידה מוגבלת', 'באופן ברור'])
})
