import { Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LawRow } from '../components/LawRow'
import { VoteSection } from '../components/VoteSection'
import { formatDate, shortCommittee } from '../lib/format'
import type { FinalVote, Law, LawDetail, Summaries, Validity } from '../lib/types'
import { countRows } from '../lib/useRows'
import { groupOf, israeliToday } from '../lib/validity'
import { render } from '../test/render'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'

// 00:30 on 1 January in Israel, still 31 December in UTC.
beforeEach(() => void vi.useFakeTimers({ now: new Date('2025-12-31T22:30:00Z') }))
afterEach(() => void vi.useRealTimers())

const until = (valid_until: string | null, more: Partial<Validity> = {}): Validity =>
  ({ scope: 'whole', valid_until, at_latest: false, source: 'summary', law_url: null, summary_changed: false, basis: 'ai', extended_by: null, extended_until: null,
    followed_by: null, outcome: null, followed_until: null, followed_at_latest: false,
    next_id: null, next_step: null, ...more })
const later = { id: 9, title: 'חוק מאריך', published_at: null }
const REPEAL: Law['repeal'] = { effective_on: '2025-01-01', basis: 'ai', source_url: 'https://x', repealing: later }
const law = (validity: Validity | null, more: Partial<Law> = {}): Law => ({
  id: 7, title: 'חוק לדוגמה', term: 25, committee: null, published_at: null, analyzed_at: '2025-01-01',
  tags: [{ axis: 'economy', direction: 1 }], repeal: null, repeals: [], domains: [], validity, ...more,
})
const VIEWS = { economy: { position: 2, importance: 1 } }
const row = (l: Law, summaries: Summaries = {}) =>
  render(<LawRow law={l} verdict={{ kind: 'positive', score: 1, contributions: [] }} summaries={summaries} />, '/laws', null, [])
const page = (validity: Validity | null, more: Partial<LawDetail> = {}, quote: string | null = null, summary_until: string | null = null) =>
  render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/7', VIEWS, [[['axes'], []], [['law', '7'], {
    ...law(validity), validity: validity && { ...validity, quote, summary_until }, official_summary: 'תקציר', plain_summary: null, initiative: null, source_url: 'https://x', documents: [],
    analysis_model: 'm', analysis_partial: false, tags: [], ...more,
  }]])
const text = (html: string) => html.replace(/<[^>]+>/g, '')
const BY_AI = 'התאריך זוהה בבינה מלאכותית וטרם אושר בידי אדם.'
const day = formatDate

it('goes by the Israeli day, and the last day is still included', () => {
  expect(israeliToday()).toBe('2026-01-01')
  expect(groupOf(law(until('2025-12-31')))).toBe('past_date')
  expect(groupOf(law(until('2026-01-01')))).toBe('standing')
})

it('says a passed date before the verdict and the title, in lists and on the page', () => {
  const said = `לפי התקציר, תוקף החוק היה עד ${day('2024-03-31')}. ייתכן שהוארך.`
  const html = row(law(until('2024-03-31')))
  expect(text(html)).toContain(said)
  expect(html).toContain(BY_AI)
  const order = ['לפי התקציר', 'מתקרב לעמדות שלך', 'חוק לדוגמה'].map((t) => html.indexOf(t))
  expect(order).toEqual([...order].sort((a, b) => a - b))
  const full = page(until('2024-03-31'))
  expect(text(full)).toContain(said)
  expect(full.indexOf('לפי התקציר, תוקף')).toBeLessThan(full.indexOf('<h1'))
})

it('names the previous summary when its words are gone, and says on the page alone that nobody read the new one', () => {
  const NOT_READ = 'התקציר הרשמי השתנה, ועוד לא בדקנו מחדש את מה שכתוב כאן על תוקף החוק.'
  const permanent = { followed_by: later, outcome: 'permanent' as const }
  for (const [more, said] of [
    [{}, `לפי התקציר הקודם, תוקף החוק היה עד ${day('2024-03-31')}. ייתכן שהוארך.`],
    [{ scope: 'part' }, `לפי התקציר הקודם, חלק מהחוק נקבע לזמן מוגבל, שהסתיים ב־${day('2024-03-31')}. ייתכן שהוארך.`],
    [{ ...permanent }, 'לפי התקציר הקודם, החוק נקבע לזמן מוגבל. ההסדר הפך לקבוע'],
    [{ ...permanent, scope: 'part' }, 'לפי התקציר הקודם, חלק מהחוק נקבע לזמן מוגבל. ההסדר הפך לקבוע'],
  ] as [Partial<Validity>, string][]) {
    const old = until('2024-03-31', { ...more, summary_changed: true })
    if (old.scope === 'whole') expect(text(row(law(old)))).toContain(said)
    expect(text(row(law(old)))).not.toContain(NOT_READ)
    expect(text(page(old))).toContain(said)
    expect(text(page(old))).toContain(NOT_READ)
    expect(groupOf(law(old))).toBe(groupOf(law({ ...old, summary_changed: false })))
  }
  expect(text(page(until('2024-03-31')))).not.toMatch(/הקודם|השתנה/)
})

it('describes a law past its date as it was passed, extended or not, and no other', () => {
  const tagged: Partial<LawDetail> = { tags: [{ axis: 'economy', direction: 1, explanation: 'x', quote: 'x' }] as LawDetail['tags'] }
  const THEN = ['מה החוק שינה כשהתקבל', 'החוק כפי שהתקבל, מול העמדות שלך', 'הניתוח מתאר את החוק כפי שהתקבל.']
  for (const past of [until('2024-03-31'), until('2024-03-31', { extended_by: later, extended_until: '2025-06-30' })]) {
    const html = page(past, tagged)
    for (const line of THEN) expect(html).toContain(line)
    expect(html).not.toContain('לפני שבוטל')
  }
  for (const other of [until('2027-01-01'), until('2024-03-31', { scope: 'part' }), until('2024-03-31', { extended_by: later, extended_until: '2026-06-30' })]) {
    const html = page(other, tagged)
    for (const line of THEN) expect(html).not.toContain(line)
  }
  expect(page(until('2024-03-31'), { ...tagged, repeal: REPEAL })).toContain('הניתוח מתאר את החוק לפני שבוטל.')
})

it('never says a law is in force or has expired', () => {
  const ahead = text(row(law(until('2027-01-01'))))
  expect(ahead).toContain(`לפי התקציר, החוק נקבע עד ${day('2027-01-01')}.`)
  expect(ahead).not.toMatch(/בתוקף|פקע|ייתכן שהוארך/)
  expect(text(row(law(until('2024-03-31'))))).not.toMatch(/בתוקף|פקע/)
})

it('shows the date of the last known extension, with a link', () => {
  const html = row(law(until('2024-03-31', { extended_by: later, extended_until: '2026-06-30' })))
  expect(text(html)).toContain(`תוקף החוק היה עד ${day('2024-03-31')}. הוארך עד ${day('2026-06-30')}.`)
  expect(html).toContain('href="/laws/9"')
  expect(html).not.toContain('ייתכן שהוארך')
  expect(text(row(law(until('2024-03-31', { extended_by: later, extended_until: '2025-06-30' }))))).toContain('ייתכן שהוארך שוב.')
  expect(text(row(law(until(null, { extended_by: later, extended_until: '2026-06-30' }))))).toContain(`לפי התקציר, החוק נקבע לזמן מוגבל. הוארך עד ${day('2026-06-30')}.`)
})

it('does not count a law as past its date when it was extended to an unknown one', () => {
  const extended = law(until('2024-03-31', { extended_by: later }))
  expect(groupOf(extended)).toBe('standing')
  expect(text(row(extended))).toContain('הוארך בחוק מאוחר יותר, בלי תאריך סיום בתקציר.')
})

it('speaks of a temporary part only on the law page', () => {
  const part = until('2024-03-31', { scope: 'part' })
  expect(row(law(part))).not.toContain('לזמן מוגבל')
  expect(text(page(part))).toContain(`חלק מהחוק נקבע לזמן מוגבל, שהסתיים ב־${day('2024-03-31')}. ייתכן שהוארך.`)
  expect(groupOf(law(part))).toBe('standing')
  expect(text(page(part))).not.toContain('עבר התאריך שנקבע')
})

/** What the page says of a law limited only in part, from its first word to the sentence on AI. */
const ofPart = (valid_until: string | null, more: Partial<Validity> = {}) => {
  const said = text(page(until(valid_until, { scope: 'part', ...more })))
  return said.slice(0, said.search(/(התאריך|ההגבלה בזמן) (זוה|והחוק)/))
}
const LIMITED = 'חלק מהחוק נקבע לזמן מוגבל'

it('says that the part ended from the day after its last day, in Israel', () => {
  const END = '2025-12-31'
  const [own, extended] = [() => ofPart(END), () => ofPart('2023-07-31', { extended_by: later, extended_until: END })]
  // A minute before midnight in Israel, and midnight. In UTC both are still the last day.
  vi.setSystemTime(new Date('2025-12-31T21:59:00Z'))
  expect(own()).toBe(`${LIMITED}, עד ${day(END)}.`)
  expect(extended()).toBe(`${LIMITED}, עד ${day('2023-07-31')}. הוארך עד ${day(END)}.`)
  vi.setSystemTime(new Date('2025-12-31T22:00:00Z'))
  expect(own()).toBe(`${LIMITED}, שהסתיים ב־${day(END)}. ייתכן שהוארך.`)
  expect(extended()).toBe(`${LIMITED}, עד ${day('2023-07-31')}. הוארך עד ${day(END)}, וגם התאריך הזה עבר. ייתכן שהוארך שוב.`)
  expect(page(until('2023-07-31', { scope: 'part', extended_by: later, extended_until: END }))).toMatch(/<a [^>]*href="\/laws\/9"[^>]*>הוארך עד [^<,]+<\/a>, וגם/)
})

it.each(['Pacific/Kiritimati', 'Pacific/Pago_Pago'])("goes by Israel's day with the visitor's clock in %s", (zone) => {
  vi.stubEnv('TZ', zone)
  try {
    expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe(zone)
    vi.setSystemTime(new Date('2025-12-31T21:59:00Z'))
    expect(ofPart('2025-12-31')).toBe(`${LIMITED}, עד ${day('2025-12-31')}.`)
    vi.setSystemTime(new Date('2025-12-31T22:00:00Z'))
    expect(ofPart('2025-12-31')).toBe(`${LIMITED}, שהסתיים ב־${day('2025-12-31')}. ייתכן שהוארך.`)
  } finally {
    vi.unstubAllEnvs()
  }
})

it('says of a part that ended which text says so, and that the date was the latest possible', () => {
  expect(ofPart('2024-07-31', { source: 'law', law_url: 'https://fs.knesset.gov.il/x.pdf' })).toBe(`לפי נוסח החוק, ${LIMITED}, שהסתיים ב־${day('2024-07-31')}. ייתכן שהוארך.`)
  expect(ofPart('2024-07-31', { at_latest: true })).toBe(`${LIMITED}, שהסתיים לכל המאוחר ב־${day('2024-07-31')}. ייתכן שהוארך.`)
  // Only the extension states a date.
  expect(ofPart(null, { extended_by: later, extended_until: '2025-06-30' })).toBe(`${LIMITED}. הוארך עד ${day('2025-06-30')}, והתאריך הזה עבר. ייתכן שהוארך שוב.`)
})

it.each([
  ['renewed', 'הסדר דומה נקבע מחדש בחוק מאוחר יותר'], ['replaced', 'הסדר חדש נקבע בחוק מאוחר יותר'],
] as const)('leaves the sentence of a part that ended as it was when a later law is named beside it (%s)', (outcome, said) => {
  const next = { followed_by: { ...later, id: 11 }, outcome }
  expect(ofPart('2023-07-31', next)).toBe(`${LIMITED}, עד ${day('2023-07-31')}. ${said}.`)
  for (const own of ['2023-07-31', null]) {
    expect(ofPart(own, { extended_by: later, extended_until: '2025-06-30', followed_until: '2028-12-31', ...next }))
      .toBe(`${LIMITED}${own ? `, עד ${day(own)}` : ''}. הוארך עד ${day('2025-06-30')}. ${said}, עד ${day('2028-12-31')}.`)
  }
})

it('changes nothing for a part with a date ahead, or without a date, nor for a whole law', () => {
  expect(ofPart('2027-06-30')).toBe(`${LIMITED}, עד ${day('2027-06-30')}.`)
  expect(ofPart(null)).toBe(`${LIMITED}.`)
  expect(ofPart('2024-03-31', { extended_by: later })).toBe(`${LIMITED}, עד ${day('2024-03-31')}. הוארך בחוק מאוחר יותר, בלי תאריך סיום בתקציר.`)
  expect(text(page(until('2024-03-31', { extended_by: later, extended_until: '2025-06-30' })))).toContain(`תוקף החוק היה עד ${day('2024-03-31')}. הוארך עד ${day('2025-06-30')}. ייתכן שהוארך שוב.`)
})

it('says a law is temporary when no date is stated, in the words of its source', () => {
  const none = until(null)
  const LIMIT = 'ההגבלה בזמן זוהתה בבינה מלאכותית וטרם אושרה בידי אדם.'
  const full = text(page(none, {}, 'כהוראת שעה לשנה'))
  expect(full).toContain('לפי התקציר, החוק נקבע לזמן מוגבל.')
  expect(full).toContain('בתקציר כתוב: „כהוראת שעה לשנה”')
  expect(full).toContain(LIMIT)
  expect(full).not.toContain(BY_AI)
  expect(text(row(law(none)))).toContain('לפי התקציר, החוק נקבע לזמן מוגבל.')

  const titled = text(page(until(null, { source: 'title' })))
  expect(titled).toContain('לפי שם החוק, החוק נקבע לזמן מוגבל.')
  expect(titled).not.toMatch(/לפי התקציר, |בתקציר כתוב/)
  expect(text(page(until(null, { scope: 'part' })))).toContain('חלק מהחוק נקבע לזמן מוגבל.')
  expect(text(page(until(null, { scope: 'part', source: 'title' })))).toContain('לפי שם החוק, חלק מהחוק נקבע לזמן מוגבל.')
})

it('keeps a temporary law without a date in its group, with its verdict', () => {
  expect(groupOf(law(until(null)))).toBe('standing')
  expect(row(law(until(null)))).toContain('מתקרב לעמדות שלך')
  expect(text(page(until(null)))).not.toContain('כשהתקבל')
})

it('links to the published law when the date is from there', () => {
  const html = page(until('2024-07-31', { source: 'law', law_url: 'https://fs.knesset.gov.il/x.pdf' }))
  expect(text(html)).toContain(`לפי נוסח החוק, תוקף החוק היה עד ${day('2024-07-31')}. ייתכן שהוארך.`)
  expect(html).toContain('href="https://fs.knesset.gov.il/x.pdf"')
  expect(html).not.toContain('לפי התקציר, ')
})

it.each([
  ['permanent', 'ההסדר הפך לקבוע בחוק מאוחר יותר.'],
  ['permanent_changed', 'ההסדר הפך לקבוע, בשינויים, בחוק מאוחר יותר.'],
  ['permanent_identical', 'הסדר זהה נקבע כקבוע בחוק מאוחר יותר.'],
] as const)('a law made permanent (%s) leaves the past date group and shows no date', (outcome, said) => {
  const made = until('2024-03-31', { extended_by: later, extended_until: '2025-06-30', followed_by: { ...later, id: 11 }, outcome })
  expect(groupOf(law(made))).toBe('standing')
  const html = page(made)
  expect(text(html)).toContain(`החוק נקבע לזמן מוגבל. ${said}`)
  expect(html).toContain('href="/laws/11"')
  expect(text(html)).not.toMatch(/תוקף החוק היה|ייתכן שהוארך|הוארך עד|התאריך זוהה|כשהתקבל/)
  expect(text(page({ ...made, scope: 'part' }))).toContain(`חלק מהחוק נקבע לזמן מוגבל. ${said}`)
  expect(groupOf(law(made, { repeal: REPEAL }))).toBe('repealed')
})

it.each([
  ['renewed', '2027-06-30', false, `הסדר דומה נקבע מחדש בחוק מאוחר יותר, עד ${day('2027-06-30')}.`],
  ['replaced', null, false, 'הסדר חדש נקבע בחוק מאוחר יותר.'],
  ['replaced', '2029-04-01', true, `הסדר חדש נקבע בחוק מאוחר יותר, עד ${day('2029-04-01')} לכל המאוחר.`],
] as const)('a law followed by a new arrangement (%s, %s) stays past its date', (outcome, followed_until, followed_at_latest, said) => {
  const old = until('2024-03-31', { followed_by: later, outcome, followed_until, followed_at_latest })
  expect(groupOf(law(old))).toBe('past_date')
  expect(text(row(law(old)))).toContain(`תוקף החוק היה עד ${day('2024-03-31')}. ${said}`)
  expect(text(row(law(old)))).not.toContain('ייתכן שהוארך')
})

it('says that the later law was found by AI too, together with the date when one is shown', () => {
  const next = { followed_by: later, outcome: 'permanent' } as const
  expect(text(page(until('2024-03-31', next)))).toContain('ההגבלה בזמן והחוק המאוחר זוהו בבינה מלאכותית וטרם אושרו בידי אדם.')
  expect(text(page(until('2024-03-31', { ...next, outcome: 'replaced' })))).toContain('התאריך והחוק המאוחר זוהו בבינה מלאכותית וטרם אושרו בידי אדם.')
  expect(text(page(until('2024-03-31', { ...next, basis: 'person' })))).not.toContain('זוהו בבינה מלאכותית')
})

it('says when a law can end before its date', () => {
  expect(text(row(law(until('2029-04-01', { at_latest: true }))))).toContain(`לפי התקציר, החוק נקבע עד ${day('2029-04-01')} לכל המאוחר.`)
})

it('says on the law page when the summary states another year', () => {
  const fromLaw = until('2024-07-31', { source: 'law', law_url: 'https://fs.knesset.gov.il/x.pdf' })
  expect(text(page(fromLaw, {}, 'x', '2023-07-31'))).toContain('בתקציר הרשמי נכתבה שנה אחרת, 2023. התאריך כאן הוא מנוסח החוק.')
  expect(text(page(fromLaw))).not.toContain('שנה אחרת')
})

it('drops the AI sentence only when a person confirmed the date', () => {
  expect(page(until('2024-03-31', { basis: 'person' }))).not.toContain(BY_AI)
})

it('says only that a law was repealed when it also passed its date', () => {
  for (const html of [row(law(until('2024-03-31'), { repeal: REPEAL })), page(until('2024-03-31'), { repeal: REPEAL })]) {
    expect(html).toContain('החוק בוטל')
    expect(html).not.toContain('לפי התקציר, ')
  }
})

const MIXED = [
  law(null), law(until('2027-01-01'), { id: 1 }), law(until('2024-03-31'), { id: 2 }), law(null, { id: 3, repeal: REPEAL }),
  law(until('2024-03-31'), { id: 4, repeal: REPEAL }), law(until('2024-03-31'), { id: 5, analyzed_at: null }),
]

it('puts every analysed law in exactly one group', () => {
  const { analysed, standing, pastDate, repealed, counts } = countRows(MIXED.map((l) => ({
    law: l, verdict: { kind: l.analyzed_at ? 'positive' as const : 'not_analyzed' as const, score: 1, contributions: [] },
  })))
  expect({ analysed, standing, pastDate, repealed }).toEqual({ analysed: 5, standing: 2, pastDate: 1, repealed: 2 })
  expect(counts.positive).toBe(standing)
})

it('filters the list by laws past their date', () => {
  const list = (query: string) => render(<LawsPage />, `/laws${query}`, null, [[['laws'], MIXED], [['axes'], []], [['summaries'], {}]])
  expect(list('?past=1')).toMatch(/role="status"[^>]*>2 חוקים/) // analysed or not, but not the repealed one
  expect(list('')).toContain('עבר התאריך שנקבע')
})

it('says what the repealed law did, and falls back to its name', () => {
  const repealing = law(null, { repeals: [{ effective_on: '2025-01-01', basis: 'ai', decision: { id: 3, title: 'חוק ישן', published_at: null } }] })
  const html = text(row(repealing, { 3: { plain: 'בקיצור', official: 'החוק מקים רשות.' } }))
  expect(html).toContain('החוק שבוטל קבע: החוק מקים רשות.')
  expect(html).not.toContain('מבטל את')
  expect(text(row(repealing))).toContain('מבטל את חוק ישן')
})

it('shortens only the names of special committees', () => {
  expect(shortCommittee('הוועדה המיוחדת לדיון בהצעת חוק פלונית')).toBe('ועדה מיוחדת')
  expect(shortCommittee('הוועדה לדיון בהצעת חוק פלונית')).toBe('ועדה מיוחדת')
  expect(shortCommittee('הוועדה המיוחדת לזכויות הילד')).toBe('הוועדה המיוחדת לזכויות הילד')
  expect(shortCommittee('ועדת הכספים')).toBe('ועדת הכספים')
})

it('quotes the remark on agreements only on its own day', () => {
  const vote = (date: string): FinalVote =>
    ({ date, method: 'electronic', totals: { for: 5, against: 0, abstained: 0, present: 0, recorded: 5 }, factions: [], replaced: [] })
  const section = (date: string) => render(<VoteSection lawId={7} />, '/laws/7', null, [[['law-vote', 7], { checked_at: 'x', vote: vote(date) }]])
  expect(section('2023-11-15')).toContain('25_ptm_3540911.doc')
  for (const other of ['2023-11-14', '2023-11-16']) expect(section(other)).not.toContain('הסכמות בין')
})
