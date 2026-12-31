import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { OUR_TOPIC_MORE, OUR_TOPIC_RULE } from '../lib/labels'
import type { Law, LawDetail } from '../lib/types'
import { render } from '../test/render'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
import { LegislatorPage } from './LegislatorPage'
import { MethodPage } from './MethodPage'

const law = (id: number, title: string, more: Partial<Law> = {}): Law => ({
  id, title, term: 25, committee: null, published_at: '2024-01-01T00:00:00Z', analyzed_at: null, tags: [], repeal: null, repeals: [], validity: null, domains: [], ...more,
})
const laws = [
  law(1, 'חוק-יסוד: דוגמה', { domains: ['justice'], domains_by: 'knesset' }),
  law(2, 'חוק שני', { domains: ['finance', 'health'], domains_by: 'knesset' }),
  law(3, 'חוק שלישי'),
]
const list = (query = '') => render(<LawsPage />, `/laws${query}`, null, [[['laws'], laws], [['axes'], []], [['summaries'], {}]])
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
const page = (more: Partial<LawDetail>) => render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/1', null, [[['axes'], []], [['law', '1'], {
  ...law(1, 'חוק שני', more), plain_summary: null, official_summary: 'קובע דבר.', initiative: null, source_url: 'https://x', documents: [], analysis_model: null, analysis_partial: false,
}]])
const BY = 'הנושאים לפי הסיווג של הכנסת לחוק המקורי.'

it('shows the topics right under the name, beside the Basic Law label', () => {
  const said = text(list())
  expect(said).toContain('חוק-יסוד: דוגמה חוק יסוד משפט')
  expect(said).toContain('חוק שני כספים בריאות')
  // Nothing, and no empty line, for a law without a topic.
  expect(list().match(/aria-label="נושאים"/g)).toHaveLength(2)
})

it('filters by the same tags, with their numbers', () => {
  expect(text(list())).toContain('נושא כספים 1 בריאות 1 משפט 1 בלי נושא 1')
  expect(text(list('?about=health'))).toMatch(/ חוק אחד .*חוק שני/)
  expect(text(list('?about=none'))).toMatch(/ חוק אחד .*חוק שלישי/)
  expect(text(list('?about=justice&basic=1'))).toContain('חוק אחד')
  expect(text(list('?about=health&basic=1'))).toContain('אין חוקים שמתאימים לסינון')
})

it('folds the other filters on a phone, unless one is on', () => {
  expect(list('?about=health')).toContain('aria-expanded="false"')
  expect(text(list())).toContain('עוד סינון')
  expect(list('?basic=1')).toContain('aria-expanded="true"')
  expect(text(list('?basic=1&knesset=25'))).toContain('פחות סינון (2 פעילים)')
})

it('says on the page of the law whose topics they are', () => {
  expect(text(page({ domains: ['finance'], domains_by: 'knesset' }))).toContain(`כספים ${BY}`)
  expect(page({ domains: ['finance'], domains_by: 'person' })).not.toContain(BY)
  expect(page({})).not.toContain(BY)
})

it('says when AI chose the topics of a law that has no analysis', () => {
  const BY_AI = 'הנושאים נבחרו בבינה מלאכותית ועוד לא נבדקו.'
  expect(text(page({ domains: ['finance'], domains_by: 'ai' }))).toContain(`כספים ${BY_AI}`)
  for (const by of ['knesset', 'person'] as const) expect(page({ domains: ['finance'], domains_by: by })).not.toContain(BY_AI)
  expect(page({ domains: ['finance'], domains_by: 'ai', analyzed_at: '2026-01-01T00:00:00Z' })).not.toContain(BY_AI)
  expect(page({})).not.toContain(BY_AI)
})

it('shows our own topic beside the others, and says that it is ours', () => {
  const OURS = 'הנושא „נשים ושוויון מגדרי” נבחר בבינה מלאכותית לפי כלל שלנו, לא בסיווג של הכנסת.'
  const listed = (query = '') => text(render(<LawsPage />, `/laws${query}`, null, [
    [['laws'], [laws[0], { ...laws[1], our_topics: ['women'] }, { ...laws[2], our_topics: ['women'] }]], [['axes'], []], [['summaries'], {}]]))
  expect(listed()).toContain('כספים 1 בריאות 1 משפט 1 נשים ושוויון מגדרי 2')
  // A law with only our topic has one, so none is left without.
  expect(listed()).not.toContain('בלי נושא')
  expect(listed()).toContain('חוק שני כספים בריאות נשים ושוויון מגדרי')
  expect(listed('?about=women')).toMatch(/ 2 חוקים /)
  expect(listed('?about=women')).toContain(OUR_TOPIC_RULE)
  expect(listed('?about=women')).toContain(`איך נבחרו החוקים ${OUR_TOPIC_MORE}`)
  expect(OUR_TOPIC_MORE).toMatch(/ הרשימה הוכנה ונבדקה בבינה מלאכותית, ואדם עוד לא עבר עליה\.$/)
  expect(text(render(<MethodPage />, '/method', null, [[['axes'], []]]))).toContain(OUR_TOPIC_MORE)
  expect(listed()).not.toContain(OUR_TOPIC_RULE)

  const both = text(page({ domains: ['finance'], domains_by: 'knesset', our_topics: ['women'], our_topic_reason: 'החוק עוסק בנושא.' }))
  expect(both).toContain(`כספים נשים ושוויון מגדרי ${BY} ${OURS} החוק עוסק בנושא.`)
  const alone = text(page({ our_topics: ['women'] }))
  expect(alone).toContain(OURS)
  expect(alone).not.toContain(BY)
})

it('has no sign of our own topic while its list is empty', () => {
  for (const html of [list(), list('?about=women'), page({ domains: ['finance'], domains_by: 'knesset', our_topics: [] })]) {
    expect(html).not.toContain('שוויון מגדרי')
    expect(html).not.toContain(OUR_TOPIC_RULE)
  }
})

it('shows them on the page of a member', () => {
  const member = {
    id: 5, first_name: 'א', last_name: 'ב', committees: [], factions: [], service: [], roles: [], replaced: [], government_titles: [],
    totals: { for: 1, against: 0, abstained: 0, present: 0, recorded: 1 }, held: 1, older_checked_on: null, covered: true,
    votes: [{ law_id: 2, title: 'חוק שני', date: '2024-01-01', result: 'for' }],
  }
  const html = render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, '/legislators/5', null, [[['laws'], laws], [['axes'], []], [['legislator', '5'], member]])
  expect(text(html)).toContain('חוק שני כספים בריאות')
})

// Made up, and only here: the site has directions once laws are analysed.
const tags = [{ axis: 'judiciary', direction: 1 }, { axis: 'economy', direction: -2 }, { axis: 'environment', direction: -1 }]

it('shows one arrow for the whole law in the list, before everything else, and no area', () => {
  const analysed = [law(1, 'חוק-יסוד: דוגמה', { tags, domains: ['justice'], domains_by: 'knesset', analyzed_at: '2026-01-01T00:00:00Z', lean: 'left', score: -1, against: ['judiciary'] })]
  const html = render(<LawsPage />, '/laws', null, [[['laws'], analysed], [['axes'], []], [['summaries'], {}]])
  expect(text(html)).toContain('חוק-יסוד: דוגמה חוק יסוד משפט')
  const row = html.slice(html.indexOf('<article'))
  expect(row.match(/<svg role="img"/g)).toHaveLength(1)
  expect(row.indexOf('aria-label="שמאל, 1"')).toBeLessThan(row.indexOf('aria-label="נושאים"'))
  expect(text(row)).not.toMatch(/כלכלה|מערכת המשפט/)
  expect(list()).not.toContain('aria-label="כיוונים"')
})

it('shows every direction on the page of the law, and who marked them', () => {
  const details = tags.map((t) => ({ ...t, explanation: 'הסבר', quote: 'ציטוט' }))
  expect(text(page({ tags: details, analyzed_at: '2026-01-01T00:00:00Z' }))).toContain('כלכלה מערכת המשפט סביבה תגיות הכיוון סומנו בבינה מלאכותית, ואדם עוד לא בדק אותן.')
  expect(page({ domains: ['finance'] })).not.toContain('תגיות הכיוון')
})
