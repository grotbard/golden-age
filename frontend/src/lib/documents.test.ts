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
