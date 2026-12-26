import { Link } from 'react-router-dom'
import { formatDate } from '../lib/format'
import type { Validity } from '../lib/types'
import { isBefore, lastDate } from '../lib/validity'
import { HowItWorks } from './Notes'

const DATE_BY_AI = 'התאריך זוהה בבינה מלאכותית וטרם אושר בידי אדם.'
const LIMIT_BY_AI = 'ההגבלה בזמן זוהתה בבינה מלאכותית וטרם אושרה בידי אדם.'

const According = ({ source, law_url }: Validity) =>
  source === 'law' && law_url
    ? <>לפי <a href={law_url} target="_blank" rel="noreferrer" className="link">נוסח החוק</a></>
    : source === 'title' ? <>לפי שם החוק</> : <>לפי התקציר</>

/** Only what the texts say. Never that a law expired or is in force. */
function Text({ validity, quote }: { validity: Validity; quote?: string | null }) {
  const { scope, valid_until, extended_by, extended_until, source, basis } = validity
  const day = formatDate(valid_until)
  const part = `חלק מהחוק נקבע לזמן מוגבל${valid_until ? `, עד ${day}` : ''}.`
  const whole = !valid_until ? 'החוק נקבע לזמן מוגבל.' : isBefore(valid_until) ? `תוקף החוק היה עד ${day}.` : `החוק נקבע עד ${day}.`
  return (
    <>
      <p>
        {/* The summary is the usual source, so a part names it only when it is another. */}
        {scope === 'part' && source === 'summary' ? part : <><According {...validity} />, {scope === 'part' ? part : whole}</>}
        {extended_by && (
          <>
            {' '}
            <Link to={`/laws/${extended_by.id}`} className="link">
              {extended_until ? `הוארך עד ${formatDate(extended_until)}` : 'הוארך בחוק מאוחר יותר'}
            </Link>
            {extended_until ? '.' : ', בלי תאריך סיום בתקציר.'}
          </>
        )}
        {isBefore(lastDate(validity)) && (extended_by ? ' ייתכן שהוארך שוב.' : ' ייתכן שהוארך.')}
      </p>
      {quote && !valid_until && <p>{source === 'law' ? 'בחוק' : 'בתקציר'} כתוב: <span className="font-law">„{quote}”</span></p>}
      {basis === 'ai' && <p className="text-sm">{valid_until || extended_until ? DATE_BY_AI : LIMIT_BY_AI} <HowItWorks /></p>}
    </>
  )
}

/** For a list row: comes before the title and any verdict. Says nothing about a law of which only a part ends. */
export function EndDateLabel({ validity }: { validity: Validity | null }) {
  if (validity?.scope !== 'whole') return null
  return <div className="mb-2 border-s-4 border-ink/40 ps-3"><Text validity={validity} /></div>
}

/** On the law's own page, before everything else. */
export function EndDateBanner({ validity }: { validity: Validity & { quote: string | null } }) {
  return (
    <section aria-label="תוקף החוק" className="border-b-2 border-ink bg-wash">
      <div className="wrap space-y-1 py-4 text-lg"><Text validity={validity} quote={validity.quote} /></div>
    </section>
  )
}
