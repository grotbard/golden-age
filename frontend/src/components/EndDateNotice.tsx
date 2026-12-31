import { Link } from 'react-router'
import { formatDate } from '../lib/format'
import { ENDINGS } from '../lib/labels'
import type { Outcome, Validity, ValidityDetail } from '../lib/types'
import { isBefore, isPermanent, lastDate } from '../lib/validity'
import { HowItWorks } from './Notes'
import { EndingLabel } from './Tags'

const DATE_BY_AI = 'התאריך זוהה בבינה מלאכותית וטרם אושר בידי אדם.'
// With a later law that made it permanent or replaced it.
const DATE_AND_LAW_BY_AI = 'התאריך והחוק המאוחר זוהו בבינה מלאכותית וטרם אושרו בידי אדם.'
const LIMIT_AND_LAW_BY_AI = 'ההגבלה בזמן והחוק המאוחר זוהו בבינה מלאכותית וטרם אושרו בידי אדם.'
const LIMIT_BY_AI = 'ההגבלה בזמן זוהתה בבינה מלאכותית וטרם אושרה בידי אדם.'

const According = ({ source, law_url, summary_changed }: Validity) =>
  source === 'law' && law_url
    ? <>לפי <a href={law_url} target="_blank" rel="noreferrer" className="link">נוסח החוק</a></>
    : source === 'title' ? <>לפי שם החוק</> : summary_changed ? <>לפי התקציר הקודם</> : <>לפי התקציר</>

/** What came next, in the words of the notice. The second part is the link. */
const OUTCOMES: Record<Outcome, [string, string]> = {
  permanent: ['ההסדר ', 'הפך לקבוע בחוק מאוחר יותר'],
  permanent_changed: ['ההסדר ', 'הפך לקבוע, בשינויים, בחוק מאוחר יותר'],
  permanent_identical: ['הסדר זהה ', 'נקבע כקבוע בחוק מאוחר יותר'],
  renewed: ['הסדר דומה ', 'נקבע מחדש בחוק מאוחר יותר'],
  replaced: ['הסדר חדש ', 'נקבע בחוק מאוחר יותר'],
}

function Followed({ validity }: { validity: Validity }) {
  const { followed_by, outcome, followed_until, followed_at_latest } = validity
  if (!followed_by || !outcome) return null
  const [before, link] = OUTCOMES[outcome]
  return (
    <>
      {' '}{before}<Link to={`/laws/${followed_by.id}`} className="link">{link}</Link>
      {followed_until && `, עד ${formatDate(followed_until)}${followed_at_latest ? ' לכל המאוחר' : ''}`}.
    </>
  )
}

/** The end of a law that no later law made permanent, and who extended it. */
function End({ validity }: { validity: Validity }) {
  const { scope, valid_until, at_latest, extended_by, extended_until, followed_by, source, summary_changed } = validity
  const day = `${formatDate(valid_until)}${at_latest ? ' לכל המאוחר' : ''}`
  const passed = !followed_by && isBefore(lastDate(validity))
  // A law of which only a part ended has no heading that says so, so its sentence does.
  // Never with a later law named beside it: that one says what came next.
  const partPassed = scope === 'part' && passed
  const part = partPassed && !extended_by
    ? `חלק מהחוק נקבע לזמן מוגבל, שהסתיים ${at_latest ? 'לכל המאוחר ' : ''}ב־${formatDate(valid_until)}.`
    : `חלק מהחוק נקבע לזמן מוגבל${valid_until ? `, עד ${day}` : ''}.`
  const whole = !valid_until ? 'החוק נקבע לזמן מוגבל.' : isBefore(valid_until) ? `תוקף החוק היה עד ${day}.` : `החוק נקבע עד ${day}.`
  return (
    <>
      {/* The summary is the usual source, so a part names it only when it is another, or an older one. */}
      {scope === 'part' && source === 'summary' && !summary_changed ? part : <><According {...validity} />, {scope === 'part' ? part : whole}</>}
      {extended_by && (
        <>
          {' '}
          <Link to={`/laws/${extended_by.id}`} className="link">
            {extended_until ? `הוארך עד ${formatDate(extended_until)}` : 'הוארך בחוק מאוחר יותר'}
          </Link>
          {!extended_until ? ', בלי תאריך סיום בתקציר.' : partPassed ? `, ${valid_until ? 'וגם התאריך הזה' : 'והתאריך הזה'} עבר.` : '.'}
        </>
      )}
      {passed && (extended_by ? ' ייתכן שהוארך שוב.' : ' ייתכן שהוארך.')}
    </>
  )
}

/** Only what the texts say. Never that a law expired or is in force. */
function Text({ validity, detail }: { validity: Validity; detail?: ValidityDetail }) {
  const { scope, valid_until, extended_until, followed_by, followed_until, source, basis } = validity
  const permanent = isPermanent(validity)
  const limited = `${scope === 'part' ? 'חלק מהחוק' : 'החוק'} נקבע לזמן מוגבל.`
  const dated = !permanent && (valid_until || extended_until || followed_until)
  const byAi = followed_by ? (dated ? DATE_AND_LAW_BY_AI : LIMIT_AND_LAW_BY_AI) : dated ? DATE_BY_AI : LIMIT_BY_AI
  return (
    <>
      <p>
        {permanent ? <>{validity.summary_changed && <><According {...validity} />, </>}{limited}</> : <End validity={validity} />}
        <Followed validity={validity} />
      </p>
      {detail?.summary_changed && <p>התקציר הרשמי השתנה, ועוד לא בדקנו מחדש את מה שכתוב כאן על תוקף החוק.</p>}
      {detail?.summary_until && (
        <p>בתקציר הרשמי נכתבה שנה אחרת, {detail.summary_until.slice(0, 4)}. התאריך כאן הוא מנוסח החוק.</p>
      )}
      {detail?.quote && !valid_until && <p>{source === 'law' ? 'בחוק' : 'בתקציר'} כתוב: <span className="font-law">„{detail.quote}”</span></p>}
      {basis === 'ai' && <p className="text-sm">{byAi} <HowItWorks /></p>}
    </>
  )
}

/** For a list row: comes before the title and any verdict. Says nothing about a law of which only a part ends. */
export function EndDateLabel({ validity, past }: { validity: Validity | null; past: boolean }) {
  if (validity?.scope !== 'whole') return null
  return (
    <div className="mb-2 border-s-4 border-ink/40 ps-3" style={past ? { borderColor: ENDINGS.past_date.colour } : undefined}>
      {past && <EndingLabel ending="past_date" />}
      <Text validity={validity} />
    </div>
  )
}

/** On the law's own page, before everything else. */
export function EndDateBanner({ validity, past }: { validity: ValidityDetail; past: boolean }) {
  return (
    <section aria-label="תוקף החוק" className="border-b-2 border-ink bg-wash">
      <div className="wrap space-y-1 py-4 text-lg">
        {past && <EndingLabel ending="past_date" />}
        <Text validity={validity} detail={validity} />
      </div>
    </section>
  )
}
