import { formatDate } from '../lib/format'
import { ENDINGS } from '../lib/labels'
import type { Law, LawDetail, Ruling } from '../lib/types'
import { isPastDate, voidedBy } from '../lib/validity'
import { EndDateBanner, EndDateLabel } from './EndDateNotice'
import { HowItWorks } from './Notes'
import { EndingLabel } from './Tags'
import { RepealedBanner, RepealedLabel } from './RepealNotice'

const Read = ({ basis }: { basis: Ruling['basis'] }) =>
  basis === 'ai' ? <p className="text-sm">פסק הדין נקרא בבינה מלאכותית וטרם נבדק בידי אדם. <HowItWorks /></p> : null
const Source = ({ ruling }: { ruling: Ruling }) => (
  <a href={ruling.source_url} target="_blank" rel="noreferrer" className="inline-block py-1 underline underline-offset-4">בג״ץ <span dir="ltr">{ruling.case_number}</span></a>
)

/**
 * What ended a law, for a list row: comes before the title and any verdict.
 * An end date says nothing about a void or repealed law, so it is left out.
 */
export function EndedLabel({ law }: { law: Law }) {
  const ruling = voidedBy(law)
  return (
    <>
      {ruling && (
        <div className="mb-2 border-s-4 ps-3" style={{ borderColor: ENDINGS.void.colour }}>
          <p><EndingLabel ending="void" /> {formatDate(ruling.ruled_on)} · <Source ruling={ruling} /></p>
          <Read basis={ruling.basis} />
        </div>
      )}
      {law.repeal ? <RepealedLabel repeal={law.repeal} /> : !ruling && <EndDateLabel validity={law.validity} past={isPastDate(law)} />}
    </>
  )
}

/** The same on the law's own page, before everything else. */
export function EndedBanner({ law }: { law: LawDetail }) {
  const ruling = voidedBy(law)
  return (
    <>
      {ruling && (
        <section aria-label="נפסל בבג״ץ" className="text-white" style={{ backgroundColor: ENDINGS.void.colour }}>
          <div className="wrap space-y-1 py-5">
            <p className="text-heading">בג״ץ הורה על בטלות החוק הזה ב־{formatDate(ruling.ruled_on)} <span className="whitespace-nowrap">(<Source ruling={ruling} />).</span></p>
            <Read basis={ruling.basis} />
          </div>
        </section>
      )}
      {law.repeal ? <RepealedBanner repeal={law.repeal} /> : !ruling && law.validity && <EndDateBanner validity={law.validity} past={isPastDate(law)} />}
    </>
  )
}
