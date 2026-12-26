import type { LawDetail } from './types'

type Doc = LawDetail['documents'][number]
export interface NamedDoc extends Doc {
  name: string
}
export interface Stage {
  name: string
  docs: NamedDoc[]
}

const STAGES: [name: string, titles: RegExp][] = [
  ['דיון מוקדם', /^הצעת חוק לדיון מוקדם/],
  ['קריאה ראשונה', /^הצעת חוק לקריאה הראשונה/],
  ['קריאה שנייה ושלישית', /^הצעת חוק לקריאה השני?יה והשלישית/],
]
const FINAL = 'חוק - פרסום ברשומות'
const UNOFFICIAL = 'חוק - נוסח לא רשמי'

/** The feed often lists one file twice, or the same text as DOC and as PDF. */
function unique(documents: Doc[]): Doc[] {
  const byFile = new Map<string, Doc>()
  for (const doc of documents) {
    const file = doc.url.replace(/\.\w+$/, '')
    const known = byFile.get(file)
    if (!known || (known.format !== 'PDF' && doc.format === 'PDF')) byFile.set(file, { ...doc, title: doc.title.trim() })
  }
  return [...byFile.values()]
}

/** Sorts a law's documents by what a reader needs first. */
export function groupDocuments(documents: Doc[]) {
  const docs = unique(documents)
  const final = docs.find((d) => d.title === FINAL)
  const unofficial = docs.find((d) => d.title === UNOFFICIAL)
  const stages: Stage[] = []
  const background: Doc[] = []
  for (const doc of docs) {
    if (doc === final || doc === unofficial) continue
    const stage = STAGES.find(([, titles]) => titles.test(doc.title))
    if (!stage) {
      background.push(doc)
      continue
    }
    // "… - לוח תיקונים" is named by what follows the reading's own name.
    const name = doc.title.replace(stage[1], '').replace(/^[\s\-–]+/, '') || 'נוסח ההצעה'
    const known = stages.find((s) => s.name === stage[0])
    if (known) known.docs.push({ ...doc, name })
    else stages.push({ name: stage[0], docs: [{ ...doc, name }] })
  }
  const order = STAGES.map(([name]) => name)
  stages.sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name))
  return { final, unofficial, stages, background }
}
