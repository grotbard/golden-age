import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { formatDate } from '../lib/format'
import type { Validity } from '../lib/types'
import { isBefore, lastDate } from '../lib/validity'
import { HowItWorks } from './Notes'

const READ_BY_AI = 'התאריך זוהה בבינה מלאכותית וטרם אושר בידי אדם.'

/** Only what the summaries say. Never that a law expired or is in force. */
function Text({ validity }: { validity: Validity }) {
  const { scope, valid_until, extended_by, extended_until, basis } = validity
  const parts: ReactNode[] = []
  if (valid_until) {
    const day = formatDate(valid_until)
    parts.push(
      scope === 'part' ? `חלק מהחוק נקבע לזמן מוגבל, עד ${day}.`
        : isBefore(valid_until) ? `לפי התקציר, תוקף החוק היה עד ${day}.`
        : `לפי התקציר, החוק נקבע עד ${day}.`,
    )
  }
  if (extended_by) {
    const what = valid_until ? 'הוארך' : scope === 'part' ? 'חלק מהחוק נקבע לזמן מוגבל והוארך' : 'החוק נקבע לזמן מוגבל והוארך'
    parts.push(
      <Link to={`/laws/${extended_by.id}`} className="link">
        {extended_until ? `${what} עד ${formatDate(extended_until)}` : `${what} בחוק מאוחר יותר`}
      </Link>,
      extended_until ? '.' : ', בלי תאריך סיום בתקציר.',
    )
  }
  if (isBefore(lastDate(validity))) parts.push(extended_by ? ' ייתכן שהוארך שוב.' : ' ייתכן שהוארך.')
  return (
    <>
      <p>{parts.map((part, i) => <span key={i}>{extended_by && valid_until && i === 1 && ' '}{part}</span>)}</p>
      {basis === 'ai' && <p className="text-sm">{READ_BY_AI} <HowItWorks /></p>}
    </>
  )
}

/** For a list row: comes before the title and any verdict. Says nothing about a law of which only a part ends. */
export function EndDateLabel({ validity }: { validity: Validity | null }) {
  if (validity?.scope !== 'whole') return null
  return <div className="mb-2 border-s-4 border-ink/40 ps-3"><Text validity={validity} /></div>
}

/** On the law's own page, before everything else. */
export function EndDateBanner({ validity }: { validity: Validity }) {
  return (
    <section aria-label="תוקף החוק" className="border-b-2 border-ink bg-wash">
      <div className="wrap space-y-1 py-4 text-lg"><Text validity={validity} /></div>
    </section>
  )
}
