import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'
import { NOT_REVIEWED } from '../components/Notes'
import { formatDate } from '../lib/format'
import type { LawDetail, Positions } from '../lib/types'
import { render } from '../test/render'
import { LawPage } from './LawPage'

const AXIS = { key: 'economy', name: 'כלכלה', negative_pole: 'א', positive_pole: 'ב', statement: '', statement_sign: 1 }
const LAW: LawDetail = {
  id: 7, title: 'חוק לדוגמה', term: 25, repeal: null, repeals: [], committee: null, initiative: null, published_at: null, source_url: 'https://x', documents: [],
  official_summary: 'תקציר', plain_summary: 'בקיצור', analyzed_at: '2026-01-01T10:00:00Z', analysis_model: 'm', analysis_partial: false,
  tags: [{ axis: 'economy', direction: 2, explanation: 'הסבר', quote: 'תקציר' }],
}
const page = (law: Partial<LawDetail>, positions: Positions | null) =>
  render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/7', positions, [
    [['axes'], [AXIS]], [['law', '7'], { ...LAW, ...law }],
  ])
const VIEWS = { economy: { position: 2, importance: 1 } }

it.each([
  ['with a verdict', LAW, VIEWS, 1],
  ['with AI text but no verdict', LAW, null, 1],
  ['when the law touches no topic', { ...LAW, tags: [] }, null, 1],
  ['when the law touches no topic, with views', { ...LAW, tags: [] }, VIEWS, 1],
  ['when nothing was analysed', { ...LAW, tags: [], plain_summary: null, analyzed_at: null }, VIEWS, 0],
])('says the analysis was not reviewed exactly once: %s', (_, law, views, times) => {
  expect(page(law, views).split(NOT_REVIEWED).length - 1).toBe(times)
})

it('says it beside the verdict when there is one', () => {
  const html = page({}, VIEWS)
  expect(html.indexOf(NOT_REVIEWED)).toBeGreaterThan(html.indexOf('מה זה אומר לגביך'))
  expect(html.indexOf(NOT_REVIEWED)).toBeLessThan(html.indexOf('שני צדדים של אותו חוק'))
})

const REPEAL = {
  effective_on: '2026-07-28', basis: 'ai' as const, source_url: 'https://x/9.pdf',
  repealing: { id: 9, title: 'חוק לדוגמה (ביטול), התשפ"ז-2026', published_at: '2026-12-19T22:00:00Z' },
}
const BY_AI = 'הביטול זוהה בבינה מלאכותית וטרם אושר בידי אדם.'

it('says first that a law was repealed, from when and by which law', () => {
  const html = page({ repeal: REPEAL }, VIEWS)
  expect(html.indexOf('החוק בוטל')).toBeLessThan(html.indexOf('<h1'))
  expect(html).toContain(`הביטול חל מ־${formatDate('2026-07-28')} ופורסם ב־${formatDate('2026-12-20')}`)
  expect(html).toContain('href="/laws/9"')
  expect(html).toContain(BY_AI)
})

it('drops the AI sentence once a person has confirmed the repeal', () => {
  const html = page({ repeal: { ...REPEAL, basis: 'person' } }, VIEWS)
  expect(html).toContain('החוק בוטל')
  expect(html).not.toContain(BY_AI)
})

it('links a repealing law to the law it repealed', () => {
  const html = page({ repeals: [{ effective_on: '2026-12-13', basis: 'ai', decision: { id: 3, title: 'חוק ישן', published_at: null } }] }, null)
  expect(html).toContain('href="/laws/3"')
  expect(html).toContain(`בוטל החל מ־${formatDate('2026-12-13')}`)
  expect(html).not.toContain('החוק בוטל<')
})

it('says nothing about repeal on other laws', () => {
  expect(page({}, VIEWS)).not.toContain('בוטל')
})
