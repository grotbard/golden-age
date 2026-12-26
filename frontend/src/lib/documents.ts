import type { LawDetail } from './types'

type Doc = LawDetail['documents'][number]
export interface NamedDoc extends Doc {
  name: string
}
export interface Stage {
  name: string
  /** One document of each kind. */
  docs: NamedDoc[]
  /** The other versions of the same documents. */
  more: NamedDoc[]
}

const STAGES: [name: string, titles: RegExp][] = [
  ['דיון מוקדם', /^הצעת חוק לדיון מוקדם/],
  ['קריאה ראשונה', /^הצעת חוק לקריאה הראשונה/],
  ['קריאה שנייה ושלישית', /^הצעת חוק לקריאה השני?יה והשלישית/],
]
const FINAL = 'חוק - פרסום ברשומות'
const UNOFFICIAL = 'חוק - נוסח לא רשמי'
// The feed's label for a copy of the same document on pink paper, and what we call it.
const PINK = /[\s\-–]*פונצ\s+בננה\s*$/
const PINK_NAME = 'עותק ורוד'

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

/** What the file is. The feed calls some PDF files "PPT", and scans "PIC". */
function format({ url, format }: Doc) {
  const ending = /\.(\w{2,4})$/.exec(url)?.[1].toUpperCase()
  if (!ending) return format
  return ending.startsWith('TIF') ? 'תמונה, TIF' : ending === 'DOCX' ? 'DOC' : ending
}

/** Old laws have the published text as a scan, a DOC and a PDF, in any order. A browser opens the PDF. */
const EASIEST = ['PDF', 'DOC']
const easiest = (docs: Doc[], title: string) => {
  const rank = (doc: Doc) => (EASIEST.includes(doc.format) ? EASIEST.indexOf(doc.format) : EASIEST.length)
  return docs.filter((d) => d.title === title).sort((a, b) => rank(a) - rank(b))[0] as Doc | undefined
}

/** Sorts a law's documents by what a reader needs first. */
export function groupDocuments(documents: Doc[]) {
  const all = unique(documents.map((doc) => ({ ...doc, format: format(doc) })))
  const docs = all.filter((doc) => !PINK.test(doc.title))
  const pink = new Set(all.filter((doc) => PINK.test(doc.title)).map((doc) => ({ ...doc, title: doc.title.replace(PINK, '') })))
  const named = (doc: Doc, name: string) => (pink.has(doc) ? `${name}, ${PINK_NAME}` : name)
  const final = easiest(docs, FINAL)
  const unofficial = easiest(docs, UNOFFICIAL)
  const stages: Stage[] = []
  const background: Doc[] = []
  const shown = new Set<string>()
  // The pink copies come last, so one is shown first only when the regular version is missing.
  for (const doc of [...docs, ...pink]) {
    if (doc === final || doc === unofficial) continue
    const stage = STAGES.find(([, titles]) => titles.test(doc.title))
    if (!stage) {
      background.push({ ...doc, title: named(doc, doc.title) })
      continue
    }
    // "… - לוח תיקונים" is named by what follows the reading's own name.
    const name = doc.title.replace(stage[1], '').replace(/^[\s\-–]+/, '') || 'נוסח ההצעה'
    let known = stages.find((s) => s.name === stage[0])
    if (!known) stages.push((known = { name: stage[0], docs: [], more: [] }))
    const kind = `${stage[0]}/${name}`
    ;(shown.has(kind) ? known.more : known.docs).push({ ...doc, name: named(doc, name) })
    shown.add(kind)
  }
  const order = STAGES.map(([name]) => name)
  stages.sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name))
  return { final, unofficial, stages, background }
}
