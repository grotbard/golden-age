import { expect, it } from 'vitest'
import { formatDate } from '../lib/format'
import type { Law } from '../lib/types'
import { render } from '../test/render'
import { LawRow } from './LawRow'

it('puts the repeal before the verdict and the title', () => {
  const law: Law = {
    id: 1, title: 'חוק לדוגמה', term: 25, committee: null, published_at: null, analyzed_at: '2026-01-01', tags: [], repeals: [], domains: [], validity: null,
    repeal: { effective_on: '2026-12-13', basis: 'ai', source_url: 'https://x', repealing: { id: 9, title: 'x', published_at: '2026-12-12T22:00:00Z' } },
  }
  const html = render(<LawRow law={law} verdict={{ kind: 'positive', score: 1, contributions: [] }} />, '/laws', null, [])
  const [repealed, verdict, title] = ['החוק בוטל', 'מתקרב לעמדות שלך', 'חוק לדוגמה'].map((t) => html.indexOf(t))
  expect(repealed).toBeGreaterThan(-1)
  expect(repealed).toBeLessThan(verdict)
  expect(verdict).toBeLessThan(title)
  expect(html).toContain(`החל מ־${formatDate('2026-12-13')}`)
  expect(html).toContain('href="/laws/9"')
})

it('never takes a repeal from the title', () => {
  const law: Law = { id: 1, title: 'חוק התקשורת (ביטול)', term: 26, committee: null, published_at: null, analyzed_at: null, tags: [], repeal: null, repeals: [], domains: [], validity: null }
  const html = render(<LawRow law={law} verdict={{ kind: 'not_analyzed', score: 0, contributions: [] }} summaries={{}} />, '/laws', null, [])
  expect(html).not.toContain('מבטל את')
  expect(html).toContain('אין תקציר רשמי לנתח. הכנסת עוד לא פרסמה אותו.')
})
