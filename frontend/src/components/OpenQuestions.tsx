import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { isOlder, OLDER_NOT_CHECKED } from '../lib/covered'
import type { Law } from '../lib/types'

/** What isn't known yet about a law, one sentence each. Only facts: nothing here says that it was repealed. */
function sentences(law: Law, page = false): [string, ReactNode][] {
  const said: [string, ReactNode][] = []
  const later = law.maybe_repealed_by
  // A recorded repeal has a notice of its own.
  if (later && !law.repeal) {
    // Always by id: no address on the site is made from a name.
    said.push(['repeal', <>התקבל חוק בשם „<Link to={`/laws/${later.id}`} className="link">{later.title}</Link>”. עוד לא בדקנו מה הוא מבטל.</>])
  }
  // Lists say it once, above them.
  if (page && isOlder(law)) said.push(['older', OLDER_NOT_CHECKED])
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
export function OpenQuestionsBanner({ law }: { law: Law }) {
  const said = sentences(law, true)
  if (said.length === 0) return null
  return (
    <section aria-label="מה עוד לא ידוע" className="border-b-2 border-ink bg-wash">
      <div className="wrap space-y-1 py-4 text-lg">{said.map(([key, text]) => <p key={key}>{text}</p>)}</div>
    </section>
  )
}
