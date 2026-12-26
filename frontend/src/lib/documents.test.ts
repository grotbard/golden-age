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
