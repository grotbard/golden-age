import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'
import { NOT_REVIEWED } from '../components/Notes'
import type { LawDetail, Positions } from '../lib/types'
import { render } from '../test/render'
import { LawPage } from './LawPage'

const AXIS = { key: 'economy', name: 'כלכלה', negative_pole: 'א', positive_pole: 'ב', statement: '', statement_sign: 1 }
const LAW: LawDetail = {
  id: 7, title: 'חוק לדוגמה', committee: null, initiative: null, published_at: null, source_url: 'https://x', documents: [],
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
