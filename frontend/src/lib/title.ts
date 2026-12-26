/**
 * Splits an official title into what a reader needs first and its legal details:
 * `חוק הגנת הצרכן (תיקון מס' 74), התשפ"ו-2026`
 *   → subject `תיקון לחוק הגנת הצרכן`, details `תיקון מס' 74`, year `התשפ"ו-2026`.
 *
 * An amendment is always called one, so it is never mistaken for the whole law,
 * and "(repeal)" comes first, so a repeal is never mistaken for the law it ends.
 * Only known wording moves to the details. Anything else stays in the subject,
 * and a title that doesn't fit the pattern is returned whole.
 */
export interface LawTitle {
  subject: string
  details: string
  year: string
}

const YEAR = /\s*,\s*(הת[^\s,()]*\s*[-–]\s*\d{4})\.?$/
const DETAIL_WORDS =
  /תיקון מס' \d+|מס' \d+|תיקוני חקיקה|תיקון חקיקה|הוראות שעה|הוראת שעה|תיקון|חרבות ברזל|נגיף הקורונה החדש/g
/** "(amendment no. 5 …)", "(no. 5 …)" or "(amendment …)", but not "(legislative amendments)". */
const AMENDS = /^(תיקון(?! חקיקה)|מס' \d)/
/** "Law to amend the X Ordinance" amends the X Ordinance, number or not. */
const AMENDS_ORDINANCE = /^חוק לתיקון (?=פקודת )/

const isDetail = (text: string) => /^[\s\-–,ו]*$/.test(text.replace(DETAIL_WORDS, ''))

/** Text and top-level bracket groups in order, or null when brackets don't match. */
function split(text: string): { text: string; bracketed: boolean }[] | null {
  const parts: { text: string; bracketed: boolean }[] = []
  let depth = 0
  let start = 0
  for (let i = 0; i < text.length; i++) {
    if (text[i] === '(' && depth++ === 0) {
      parts.push({ text: text.slice(start, i).trim(), bracketed: false })
      start = i + 1
    } else if (text[i] === ')') {
      if (--depth < 0) return null
      if (depth === 0) {
        parts.push({ text: text.slice(start, i).trim(), bracketed: true })
        start = i + 1
      }
    }
  }
  if (depth !== 0) return null
  parts.push({ text: text.slice(start).trim(), bracketed: false })
  return parts.filter((p) => p.text)
}

export function splitTitle(title: string): LawTitle {
  const clean = title.replace(/\s+/g, ' ').replace(/׳/g, "'").trim()
  const year = clean.match(YEAR)
  const parts = split(year ? clean.slice(0, year.index).trim() : clean)
  if (!parts || parts[0]?.bracketed !== false) return { subject: title, details: '', year: '' }

  const subject: string[] = []
  const details: string[] = []
  let amends = false
  let repeals = false
  for (const part of parts) {
    amends ||= part.bracketed && AMENDS.test(part.text)
    if (!part.bracketed) subject.push(part.text)
    else if (part.text === 'ביטול') repeals = true
    else if (isDetail(part.text)) details.push(part.text)
    else subject.push(`(${part.text})`)
  }
  const name = subject.join(' ')
  amends ||= AMENDS_ORDINANCE.test(name)
  const amended = name.replace(AMENDS_ORDINANCE, '')
  return {
    subject: repeals ? (amends ? `ביטול התיקון ל${amended}` : `ביטול ${name}`) : amends ? `תיקון ל${amended}` : name,
    details: details.join(' · '),
    year: year?.[1] ?? '',
  }
}
