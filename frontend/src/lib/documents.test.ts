import { expect, it } from 'vitest'
import { groupDocuments } from './documents'

const doc = (title: string, file: string, format = 'PDF') => ({ title, format, url: `https://x/${file}` })

it('names documents, drops repeats and orders the readings', () => {
  const groups = groupDocuments([
    doc('הצעת חוק לקריאה השנייה והשלישית', 'b.pdf'),
    doc('הצעת חוק לקריאה השנייה והשלישית', 'b.pdf'),
    doc('הצעת חוק לקריאה השנייה והשלישית - לוח תיקונים', 'c.pdf'),
    doc('הצעת חוק לדיון מוקדם', 'a.docx', 'DOC'),
    doc('הצעת חוק לדיון מוקדם', 'a.pdf'),
    doc('חוק - פרסום ברשומות ', 'final.pdf'),
    doc('חומר רקע', 'r.pdf'),
  ])
  expect(groups.final?.url).toBe('https://x/final.pdf')
  expect(groups.stages.map((s) => [s.name, s.docs.map((d) => `${d.name} ${d.format}`)])).toEqual([
    ['דיון מוקדם', ['נוסח ההצעה PDF']],
    ['קריאה שנייה ושלישית', ['נוסח ההצעה PDF', 'לוח תיקונים PDF']],
  ])
  expect(groups.background).toHaveLength(1)
})

it('opens the published text of an old law as a PDF, and names files by what they are', () => {
  const published = [doc('חוק - פרסום ברשומות', '5_1.TIF', 'PIC'), doc('חוק - פרסום ברשומות', '5_3.DOC', 'DOC'), doc('חוק - פרסום ברשומות', '5_2.PDF', 'PPT')]
  const groups = groupDocuments(published)
  expect([groups.final?.url, groups.final?.format]).toEqual(['https://x/5_2.PDF', 'PDF'])
  expect(groups.background.map((d) => d.format)).toEqual(['תמונה, TIF', 'DOC'])
  expect(groupDocuments(published.slice(0, 1)).final?.format).toBe('תמונה, TIF')
})

const SECOND = 'הצעת חוק לקריאה השנייה והשלישית'
const OLD_SPELLING = 'הצעת חוק לקריאה השניה והשלישית'
const named = (docs: Parameters<typeof groupDocuments>[0]) => {
  const { stages, background } = groupDocuments(docs)
  expect(background).toEqual([])
  return stages.map((s) => [s.name, s.docs.map((d) => d.name), s.more.map((d) => d.name)])
}

// The five labels of the feed, as it writes them.
it.each([
  [`${OLD_SPELLING} - פונצ  בננה`, SECOND, 'נוסח ההצעה'],
  [`${OLD_SPELLING} - לוח תיקונים-פונצ בננה`, `${SECOND} - לוח תיקונים`, 'לוח תיקונים'],
  [`${SECOND} - לוח תיקונים-פונצ בננה`, `${SECOND} - לוח תיקונים`, 'לוח תיקונים'],
  [`${SECOND} - הנחה מחדש- פונצ בננה`, `${SECOND} - הנחה מחדש`, 'הנחה מחדש'],
  [`${SECOND} - הנחה מחדש-פונצ בננה`, `${SECOND} - הנחה מחדש`, 'הנחה מחדש'],
])('folds a pink copy away after the regular version: %s', (pink, regular, name) => {
  expect(named([doc(pink, 'pink.pdf'), doc(regular, 'a.pdf'), doc(regular, 'b.pdf')]))
    .toEqual([['קריאה שנייה ושלישית', [name], [name, `${name}, עותק ורוד`]]])
})

it('shows a pink copy directly when its regular version is missing', () => {
  // Bill 552728.
  expect(named([
    doc(`${SECOND} - לוח תיקונים`, 'table.pdf'), doc(`${SECOND} - הנחה מחדש`, 'again.pdf'), doc(`${OLD_SPELLING} - פונצ  בננה`, 'pink.pdf'),
    doc(`${SECOND} - הנחה מחדש-פונצ בננה`, 'again_pink.pdf'), doc(`${OLD_SPELLING} - לוח תיקונים-פונצ בננה`, 'table_pink.pdf'),
  ])).toEqual([['קריאה שנייה ושלישית', ['לוח תיקונים', 'הנחה מחדש', 'נוסח ההצעה, עותק ורוד'], ['הנחה מחדש, עותק ורוד', 'לוח תיקונים, עותק ורוד']]])
  // Bill 2162982.
  expect(named([doc(`${OLD_SPELLING} - פונצ  בננה`, 'pink.pdf'), doc(`${SECOND} - הנחה מחדש`, 'again.pdf')]))
    .toEqual([['קריאה שנייה ושלישית', ['הנחה מחדש', 'נוסח ההצעה, עותק ורוד'], []]])
})
