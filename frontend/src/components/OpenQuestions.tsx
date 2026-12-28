import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { isOlder, OLDER_NOT_CHECKED } from '../lib/covered'
import { formatDate } from '../lib/format'
import type { Law, LawDetail, OfficialStatus } from '../lib/types'
import { OfficialLabel } from './Tags'

/** In place of "we didn't check": only what the Knesset's list says, never as our own finding. */
const STATUS: Record<OfficialStatus['status'], (endedOn: string | null, explained?: boolean) => string> = {
  // Our explanation says what changed since.
  valid: (_, explained) => `לפי מאגר הכנסת, החוק הזה תקף. המאגר לא תמיד מעודכן${explained ? '' : ', ולא בדקנו אם החוק תוקן מאז'}.`,
  repealed: () => 'לפי מאגר הכנסת, החוק הזה בוטל.',
  expired: (endedOn) => `לפי מאגר הכנסת, החוק הזה פקע${endedOn ? ` ב־${formatDate(endedOn)}` : ''}.`,
  outdated: () => 'במאגר הכנסת החוק הזה מסומן „נושן”.',
}
const official = ({ status, ended_on, read_on }: OfficialStatus, explained?: boolean) => (
  <><OfficialLabel status={status} /> {STATUS[status](ended_on, explained)} <span className="block text-sm text-ink-soft">המקור: המאגר הפתוח של הכנסת, נקרא ב־{formatDate(read_on)}.</span></>
)

/** What isn't known yet about a law, one sentence each. Only facts: nothing here says that it was repealed. */
function sentences(law: Law & Pick<Partial<LawDetail>, 'official_status'>, page = false): [string, ReactNode][] {
  const said: [string, ReactNode][] = []
  const later = law.maybe_repealed_by
  // A recorded repeal has a notice of its own.
  if (later && !law.repeal) {
    // Always by id: no address on the site is made from a name.
    said.push(['repeal', <>התקבל חוק בשם „<Link to={`/laws/${later.id}`} className="link">{later.title}</Link>”. עוד לא בדקנו מה הוא מבטל.</>])
  }
  // Lists say it once, above them.
  if (page && isOlder(law) && (law.official_status || !law.explained)) said.push(['older', law.official_status ? official(law.official_status, law.explained) : OLDER_NOT_CHECKED])
  if (law.awaiting_check) said.push(['new', 'החוק חדש באתר, ועוד לא בדקנו אם הוא מבטל חוק אחר או מוגבל בזמן.'])
  if (law.missing) said.push(['missing', 'החוק לא מופיע כרגע במאגר הפתוח של הכנסת. המידע כאן הוא מהפעם האחרונה שהופיע בו.'])
  if (law.analysis_removed) said.push(['analysis', 'התקציר הרשמי השתנה, והחוק ינותח מחדש.'])
  return said
}

/** For a list row: comes before the title and any verdict. */
export function OpenQuestionsLabel({ law }: { law: Law }) {
  const said = sentences(law)
  if (said.length === 0) return null
  return <div className="mb-2 border-s-4 border-ink/40 ps-3">{said.map(([key, text]) => <p key={key}>{text}</p>)}</div>
}

/** On the law's own page, before everything else. */
export function OpenQuestionsBanner({ law }: { law: Law & Pick<Partial<LawDetail>, 'official_status'> }) {
  const said = sentences(law, true)
  if (said.length === 0) return null
  return (
    <section aria-label="מה עוד לא ידוע" className="border-b-2 border-ink bg-wash">
      <div className="wrap space-y-1 py-4 text-lg">{said.map(([key, text]) => <p key={key}>{text}</p>)}</div>
    </section>
  )
}
