import { Link, useLocation } from 'react-router'
import { isOlder } from '../lib/covered'
import { formatDate, shortCommittee } from '../lib/format'
import { leanOf, NOT_ANALYSED, NOTHING_TO_ANALYSE } from '../lib/score'
import { splitTitle } from '../lib/title'
import type { Law, Summaries } from '../lib/types'
import type { Verdict, VerdictKind } from '../lib/verdict'
import { OpenQuestionsLabel } from './OpenQuestions'
import { RepealsLine } from './RepealNotice'
import { EndedLabel } from './RulingNotice'
import { LawTags } from './Tags'
import { VerdictBadge } from './VerdictBadge'

export interface Row {
  law: Law
  verdict: Verdict
}

const OURS_ON_ITS_PAGE = 'יש הסבר שלנו בדף החוק.'

/** Rows are labelled only when the law really pulls somewhere for this visitor. */
const LABELLED: VerdictKind[] = ['positive', 'negative', 'mixed']

export function LawRow({ law, verdict, summaries, showOutcome = false, votedOn, fullCommittee = false }: Row & {
  /** undefined while loading, null when they could not be loaded */
  summaries?: Summaries | null
  /** Label every outcome, for a list filtered by it. */
  showOutcome?: boolean
  /** The day of the final vote, for a list that goes by it. */
  votedOn?: string
  /** The committee's name as the Knesset gives it, for a list that goes by it. */
  fullCommittee?: boolean
}) {
  const { pathname, search } = useLocation()
  const { subject, details } = splitTitle(law.title)
  const text = summaries?.[law.id]
  return (
    <li className="py-6">
      <article>
        <EndedLabel law={law} />
        <OpenQuestionsLabel law={law} />
        {(showOutcome || LABELLED.includes(verdict.kind)) && <div className="mb-2"><VerdictBadge kind={verdict.kind} /></div>}
        <h3 className="text-xl font-semibold leading-snug">
          {/* The law page links back to the list as it was. */}
          <Link to={`/laws/${law.id}`} state={pathname === '/laws' ? { search } : undefined}
            className="decoration-gold decoration-[3px] underline-offset-4 hover:underline">{subject}</Link>
        </h3>
        <LawTags law={law} />
        {/* Once the texts have loaded, or failed to. */}
        {law.repeals.length > 0 && summaries !== undefined && <RepealsLine repeals={law.repeals} summaries={summaries ?? {}} />}
        {summaries === null ? null : !summaries ? (
          <div data-loading className="mt-3 h-4 w-4/5 rounded bg-wash" />
        ) : text?.plain ? (
          <p className="mt-1.5 line-clamp-3 sm:line-clamp-2">{text.plain}</p>
        ) : text?.official ? (
          <p className="mt-1.5 line-clamp-3 sm:line-clamp-2">
            <span className="text-ink-soft">מהתקציר הרשמי: </span>
            <span className="font-law text-[1.05rem]">{text.official}</span>
          </p>
        ) : leanOf(law) === 'no_summary' && (
          <p className="mt-1.5 text-sm text-ink-soft">
            {NOTHING_TO_ANALYSE}.{!isOlder(law) && !law.repeals.length && ' הכנסת עוד לא פרסמה אותו.'}{law.explained && ` ${OURS_ON_ITS_PAGE}`}
          </p>
        )}
        <p className="mt-2 text-sm text-ink-soft">
          {[leanOf(law) === 'not_analysed' && NOT_ANALYSED, votedOn && `ההצבעה הסופית: ${formatDate(votedOn)}`, votedOn && law.published_at ? `פורסם: ${formatDate(law.published_at)}` : formatDate(law.published_at), fullCommittee ? law.committee : shortCommittee(law.committee), details].filter(Boolean).join(' · ')}
        </p>
      </article>
    </li>
  )
}
