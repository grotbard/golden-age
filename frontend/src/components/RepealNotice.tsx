import { Fragment } from 'react'
import { Link } from 'react-router'
import { formatDate } from '../lib/format'
import { ENDINGS } from '../lib/labels'
import { splitTitle } from '../lib/title'
import type { Basis as Reader, LawRef, Repeal, Repealed, Summaries } from '../lib/types'
import { HowItWorks } from './Notes'
import { EndingLabel } from './Tags'

const READ_BY: Record<Reader, string | null> = {
  ai: 'הביטול זוהה בבינה מלאכותית וטרם אושר בידי אדם.',
  ai_checked: 'בינה מלאכותית בדקה את הביטול מול הנוסח הרשמי ומול דיווחים בתקשורת.',
  person: null,
}
const Basis = ({ basis }: { basis: Reader }) => (READ_BY[basis] ? <p className="text-sm">{READ_BY[basis]} <HowItWorks /></p> : null)

const BEFORE_START = 'החוק בוטל לפני שנכנס לתוקף.'

/** "from 13 December", with the publication day too when the repeal applies from another day. */
function when({ effective_on, repealing }: Repeal) {
  const from = formatDate(effective_on)
  const published = formatDate(repealing.published_at)
  return published && published !== from ? `הביטול חל מ־${from} ופורסם ב־${published}` : `החל מ־${from}`
}

/** For a list row: comes before the title and any verdict. */
export function RepealedLabel({ repeal }: { repeal: Repeal }) {
  return (
    <div className="mb-2 border-s-4 ps-3" style={{ borderColor: ENDINGS.repealed.colour }}>
      <p>
        <EndingLabel ending="repealed" /> {when(repeal)} ·{' '}
        <Link to={`/laws/${repeal.repealing.id}`} className="link">לחוק המבטל</Link>
      </p>
      {repeal.before_start && <p>{BEFORE_START}</p>}
      <Basis basis={repeal.basis} />
    </div>
  )
}

/** The first thing on the page of a repealed law. */
export function RepealedBanner({ repeal }: { repeal: Repeal }) {
  return (
    <section aria-label="החוק בוטל" className="bg-ink text-white">
      <div className="wrap space-y-1 py-5">
        <p className="text-heading">החוק בוטל</p>
        <p>{when(repeal)}.{repeal.before_start && ` ${BEFORE_START}`}</p>
        <p>
          החוק המבטל:{' '}
          <Link to={`/laws/${repeal.repealing.id}`} className="inline-block py-1 font-medium underline underline-offset-4">{splitTitle(repeal.repealing.title).subject}</Link>
          {' · '}
          <a href={repeal.source_url} target="_blank" rel="noreferrer" className="inline-block py-1 underline underline-offset-4">הנוסח שפורסם (PDF)</a>
        </p>
        <Basis basis={repeal.basis} />
      </div>
    </section>
  )
}

/** The amendment, not "an amendment", once it is known which one was repealed. */
const name = (law: LawRef) => splitTitle(law.title).subject.replace(/^תיקון ל/, 'התיקון ל')
const LawLink = ({ law, className = 'link' }: { law: LawRef; className?: string }) => (
  <Link to={`/laws/${law.id}`} className={className}>{name(law)}</Link>
)
/** Said once for the row: what the least checked of its repeals rests on. */
const weakest = (repeals: Repealed[]) => (['ai', 'ai_checked'] as const).find((basis) => repeals.some((r) => r.basis === basis)) ?? 'person'

/** What a repealing law does, for its list row: the title names the repealed law, so this says what it did. */
export function RepealsLine({ repeals, summaries }: { repeals: Repealed[]; summaries: Summaries }) {
  const told = repeals.filter((r) => summaries[r.decision.id]?.official)
  const untold = repeals.filter((r) => !told.includes(r))
  return (
    <div className="mt-1.5">
      {told.map(({ decision }) => (
        <p key={decision.id} className="line-clamp-3 sm:line-clamp-2">
          <Link to={`/laws/${decision.id}`} className="link">החוק שבוטל</Link> קבע:{' '}
          <span className="font-law text-[1.05rem]">{summaries[decision.id].official}</span>
        </p>
      ))}
      {untold.length > 0 && (
        <p>מבטל את {untold.map(({ decision }, i) => <Fragment key={decision.id}>{i > 0 && ' ואת '}<LawLink law={decision} /></Fragment>)}</p>
      )}
      <Basis basis={weakest(repeals)} />
    </div>
  )
}

/** The first thing about a repealing law on its own page. */
export function Repeals({ repeals }: { repeals: Repealed[] }) {
  if (repeals.length === 0) return null
  return (
    <section>
      <h2 className="text-heading">מה החוק מבטל</h2>
      <ul className="mt-3 space-y-3">
        {repeals.map(({ decision, effective_on, basis }) => (
          <li key={decision.id}>
            <p className="text-xl"><LawLink law={decision} className="link inline-block py-1" /></p>
            <p>בוטל החל מ־{formatDate(effective_on)}.</p>
            <Basis basis={basis} />
          </li>
        ))}
      </ul>
    </section>
  )
}
