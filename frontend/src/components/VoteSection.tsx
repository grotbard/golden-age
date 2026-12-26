import { Link } from 'react-router-dom'
import { formatDate } from '../lib/format'
import { useLawVote } from '../lib/queries'
import type { FactionVotes, FinalVote, VoteTotals } from '../lib/types'
import { NOT_RECORDED, RESULT_NAME, RESULTS, SEATS, WHY_NOT_RECORDED } from '../lib/votes'
import { LoadError } from './Notes'

/** The one day whose transcript we know explains the few votes. It says nothing about other days. */
const AGREEMENTS_DAY = '2023-11-15'
const AGREEMENTS_TRANSCRIPT = 'https://fs.knesset.gov.il/25/Plenum/25_ptm_3540911.doc'

/** Counts in plain ink: green, blue or orange would suggest a judgement. */
export function Totals({ totals }: { totals: VoteTotals }) {
  return (
    <dl className="flex flex-wrap gap-x-8 gap-y-3">
      {RESULTS.map((r) => (
        <div key={r} className="flex flex-col-reverse">
          <dt>{RESULT_NAME[r]}</dt>
          <dd className="text-3xl font-bold leading-tight">{totals[r]}</dd>
        </div>
      ))}
    </dl>
  )
}

/** The vote that passed a law, and how each member voted. */
export function VoteSection({ lawId }: { lawId: number }) {
  const { data, isError, refetch } = useLawVote(lawId)
  return (
    <section>
      <h2 className="text-heading">ההצבעה הסופית</h2>
      {isError ? <LoadError text="לא הצלחנו לטעון את ההצבעה." onRetry={() => refetch()} />
        : !data ? <div data-loading className="mt-4 h-16 max-w-md rounded bg-wash" />
        : !data.checked_at ? <p className="mt-3">עוד לא חיפשנו את ההצבעה על החוק הזה במאגר הכנסת.</p>
        : !data.vote ? <p className="mt-3">לא נמצאה הצבעה סופית רשומה.</p>
        : <Vote vote={data.vote} />}
    </section>
  )
}

function Vote({ vote }: { vote: FinalVote }) {
  const { totals } = vote
  if (!totals) {
    return <p className="mt-3">ההצבעה בקריאה השלישית נערכה ב־{formatDate(vote.date)} בהרמת ידיים, ולא נרשמה לפי שמות.</p>
  }
  return (
    <>
      <p className="mb-4 mt-1 text-ink-soft">
        קריאה שלישית, {formatDate(vote.date)}{vote.method === 'roll_call' && ', הצבעה שמית'}
      </p>
      <Totals totals={totals} />
      <p className="mt-4 text-lg font-semibold">בהצבעה נרשמו {totals.recorded} מתוך {SEATS} חברי הכנסת.</p>
      {totals.recorded < SEATS && <p className="mt-1 max-w-[42rem] text-ink-soft">{WHY_NOT_RECORDED}</p>}
      {vote.date === AGREEMENTS_DAY && (
        <p className="mt-2 max-w-[42rem] text-ink-soft">
          באותו יום, לפני ההצבעות על חוק הארכת תקופות ודחיית מועדים, אמר יושב ראש הישיבה: „בגלל שיש הסכמות בין הקואליציה לקואליציה [כך בפרוטוקול], הנוכחות די דלה.”{' '}
          <a href={AGREEMENTS_TRANSCRIPT} target="_blank" rel="noreferrer" className="link">לפרוטוקול הישיבה (Word)</a>
        </p>
      )}
      {vote.replaced.length > 0 && (
        <p className="mt-2 max-w-[42rem] text-ink-soft">
          חילופים באותו יום: {vote.replaced.map((m, i) => (
            <span key={m.id}>{i > 0 && ', '}<Link to={`/legislators/${m.id}`} className="link">{m.name}</Link></span>
          ))}. המאגר לא מציין שעה, ולכן לא ידוע מי כיהן בזמן ההצבעה, והם לא נספרים כאן.
        </p>
      )}
      <details className="mt-5 border-y border-line py-3">
        <summary className="min-h-11 cursor-pointer content-center text-lg font-semibold">ההצבעה של כל חבר וחברת כנסת</summary>
        <p className="text-ink-soft">לפי הסיעה ביום ההצבעה.</p>
        {vote.factions.map((f) => <Faction key={f.id} faction={f} />)}
      </details>
    </>
  )
}

function Faction({ faction }: { faction: FactionVotes }) {
  const groups = [...RESULTS, null]
    .map((result) => ({ result, members: faction.members.filter((m) => m.result === result) }))
    .filter((g) => g.members.length > 0)
  return (
    <section className="border-t border-line py-4 first-of-type:mt-3">
      <h3 className="font-semibold">{faction.name ?? 'ללא סיעה'} ({faction.members.length})</h3>
      <dl className="mt-1 space-y-1.5">
        {groups.map(({ result, members }) => (
          <div key={result} className="sm:grid sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-x-4">
            <dt className={result ? 'font-medium' : 'text-ink-soft'}>{result ? RESULT_NAME[result] : NOT_RECORDED}: {members.length}</dt>
            <dd className="leading-8">
              {members.map((m, i) => (
                <span key={m.id}>
                  {i > 0 && ', '}
                  <Link to={`/legislators/${m.id}`} className="link">{m.name}</Link>
                  {m.left_faction && ` (הסיעה הרשומה השתנתה באותו יום; קודם: ${m.left_faction})`}
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
