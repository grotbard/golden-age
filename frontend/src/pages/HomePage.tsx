import { Link } from 'react-router'
import { ArrowLink } from '../components/Arrow'
import { Mark } from '../components/Layout'
import { LawRow, type Row } from '../components/LawRow'
import { MonthList } from '../components/MonthList'
import { ListSkeleton, LoadError, LOADING_LAWS, NoLawsYet, NotReviewed } from '../components/Notes'
import { LawTags } from '../components/Tags'
import { mainTag, TwoViews } from '../components/TwoViews'
import { VERDICTS } from '../components/VerdictBadge'
import type { Counted } from '../lib/chains'
import { analysedOf, countLaws, theLaws } from '../lib/format'
import { useAxes, useExample, useSummaries } from '../lib/queries'
import { useSession } from '../lib/session'
import { markOf } from '../lib/score'
import { splitTitle } from '../lib/title'
import { clearestBothWays, hasText, useRows } from '../lib/useRows'
import { useTitle } from '../lib/useTitle'
import { OUTCOMES, type Outcome } from '../lib/verdict'

const LATEST = 8
/** With fewer analysed laws, big totals would claim more than they show. */
const ENOUGH_FOR_TOTALS = 100

export function HomePage() {
  useTitle()
  const { laws, rows, covered, topics, analysed, standing, pastDate, repealed, voided, continued, counts, groups, chains, lastNotAnalysed } = useRows()
  const summaries = useSummaries()
  const { positions } = useSession()
  const failed = laws.isError || summaries.isError
  const example = useExample()
  const counted = rows.filter((r) => groups.get(r.law.id) === 'standing')
  // One link for the page, beside the first arrow on it.
  const above = positions ? analysed > 0 && clearestBothWays(counted, chains).length > 0 : Boolean(example.data && markOf(example.data) !== null)

  return (
    <>
      {!positions ? <Intro />
        : analysed > 0 ? <Result rows={counted} {...{ analysed, standing, pastDate, repealed, voided, continued, counts, chains, lastNotAnalysed }} />
        : <Saved nothingAnalysed={laws.isSuccess} />}

      {topics.length > 0 && (
        <section className="wrap pt-14">
          <h2 className="text-heading">לפי נושאי השאלון</h2>
          <ul className="mt-4 flex flex-wrap gap-2.5">
            {topics.map(({ axis, count }) => (
              <li key={axis.key}>
                <Link to={`/laws?topic=${axis.key}`} className="pill">
                  {axis.name} <span aria-label={countLaws(count)}>{count}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="wrap pt-14">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6">
          <h2 className="text-title">החוקים האחרונים</h2>
          <Link to="/laws" className="link min-h-11 content-center font-medium">לכל החוקים</Link>
        </div>
        {failed ? (
          <LoadError text="לא הצלחנו לטעון את החוקים." onRetry={() => Promise.all([laws.refetch(), summaries.refetch()])} />
        ) : !laws.data || !summaries.data ? (
          <ListSkeleton text={LOADING_LAWS} />
        ) : laws.data.length === 0 ? (
          <NoLawsYet />
        ) : (
          <Latest arrowLink={!above} rows={covered} analysed={analysed} summaries={summaries.data} />
        )}
      </section>
    </>
  )
}

/** The newest laws, so only of the Knessets that are covered. */
function Latest({ arrowLink, rows, analysed, summaries }: { arrowLink: boolean; rows: Row[]; analysed: number; summaries: NonNullable<ReturnType<typeof useSummaries>['data']> }) {
  const explained = rows.filter((r) => hasText(r.law, summaries))
  const waiting = rows.length - explained.length
  return (
    <>
      <p className="text-ink-soft">
        {analysed === 0 ? 'עדיין לא ניתחנו את החוקים, ולכן מוצג התקציר הרשמי של הכנסת.'
          : analysed < rows.length && analysedOf(analysed, rows.length)}
      </p>
      {arrowLink && analysed > 0 && <p className="mt-1"><ArrowLink /></p>}
      <MonthList rows={explained.slice(0, LATEST)} summaries={summaries} />
      {waiting > 0 && (
        <p className="border-t border-line pt-5">
          <Link to="/laws?waiting=1" className="link inline-block min-h-11 content-center font-medium">
            {waiting === 1 ? 'עוד חוק אחד ממתין לתקציר של הכנסת' : `עוד ${countLaws(waiting)} ממתינים לתקציר של הכנסת`}
          </Link>
        </p>
      )}
    </>
  )
}

function Intro() {
  const example = useExample()
  const axes = useAxes()
  const law = example.data
  const axis = law && axes.data?.find((a) => a.key === mainTag(law.tags)?.axis)
  const title = law && splitTitle(law.title)
  return (
    <section className="overflow-hidden bg-gold">
      <div className="wrap relative grid items-center gap-10 py-10 sm:py-16 lg:min-h-[30rem] lg:grid-cols-[5fr_6fr] lg:gap-14">
        <div className="relative z-[1]">
          <h1 className="text-display">הם החליטו.{' '}<br />תורך לדעת.</h1>
          <p className="mt-5 max-w-lg text-lg">
            כאן רואים מה חוקים של הכנסת משנים בפועל, ואם הם מתקרבים לעמדות שלך או מתרחקים מהן.
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link to="/views" className="btn-primary px-7 text-lg">לשאלון: עשר שאלות</Link>
            <Link to="/laws" className="link min-h-11 content-center font-medium">לכל החוקים</Link>
          </div>
          <p className="mt-4 text-sm">בלי הרשמה. התשובות נשארות בדפדפן שלך.</p>
        </div>
        {law && axis && title ? (
          <div className="min-w-0">
            <p className="mb-3 text-lg font-semibold leading-snug">
              <Link to={`/laws/${law.id}`} className="link decoration-ink/60">{title.subject}</Link>
                            {title.details && <span className="block text-sm font-normal">{title.details}</span>}
            </p>
            <LawTags law={law} />
            <p className="mb-3">{markOf(law) !== null && <ArrowLink className="decoration-ink/60" />}</p>
            <TwoViews law={law} axis={axis}><NotReviewed /></TwoViews>
          </div>
        ) : (
          // The two halves of the logo, large: the page is whole without an example.
          <Mark className="hidden h-[26rem] w-[26rem] justify-self-center lg:block" />
        )}
      </div>
    </section>
  )
}

/** The visitor has answered, but there is nothing to compare the answers with. */
function Saved({ nothingAnalysed }: { nothingAnalysed: boolean }) {
  return (
    <section className="bg-gold">
      <div className="wrap py-9 sm:py-12">
        <h1 className="text-title">העמדות שלך נשמרו</h1>
        {/* Said only once the laws have loaded and it is known to be true. */}
        {nothingAnalysed && (
          <p className="mt-3 max-w-2xl text-lg">
            עוד לא ניתחנו אף חוק, ולכן אין עדיין למה להשוות אותן. כשיהיו חוקים מנותחים, ההשוואה תופיע כאן.
          </p>
        )}
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link to="/laws" className="btn-primary">לכל החוקים</Link>
          <Link to="/views" className="link min-h-11 content-center font-medium">עדכון העמדות שלי</Link>
        </div>
      </div>
    </section>
  )
}

/** Shown only on this visitor's screen; nothing here goes into a link or the page title. */
function Result({ rows, analysed, standing, pastDate, repealed, voided, continued, counts, chains, lastNotAnalysed }: {
  /** Without the laws that are counted apart. */
  rows: Row[]
  analysed: number
  standing: number
  pastDate: number
  repealed: number
  voided: number
  continued: number
  counts: Record<Outcome, number>
  chains: Counted['chains']
  lastNotAnalysed: number
}) {
  const summaries = useSummaries()
  const totals = analysed >= ENOUGH_FOR_TOTALS
  const clearest = clearestBothWays(rows, chains)
  const topics = (useAxes().data ?? [])
    .map((axis) => {
      const points = rows.flatMap((r) => r.verdict.contributions.filter((c) => c.tag.axis === axis.key).map((c) => c.points))
      return { axis, toward: points.filter((p) => p > 0).length, away: points.filter((p) => p < 0).length }
    })
    .filter((t) => t.toward + t.away > 0)
    .sort((a, b) => b.toward + b.away - a.toward - a.away)

  return (
    <section>
      <div className="bg-gold">
        <div className="wrap py-9 sm:py-12">
          <h1 className="max-w-3xl text-title">{totals ? 'מה הכנסת עשתה, מול העמדות שלך' : 'החוקים שניתחנו, מול העמדות שלך'}</h1>
          <p className="mt-3 max-w-2xl text-lg">
            זה כולל רק {theLaws(analysed)} שניתחנו עד עכשיו. {analysed === 1 ? 'הוא' : 'הם'} לא מדגם מייצג של עבודת הכנסת.
          </p>
          <Link to="/views" className="link mt-2 inline-block min-h-11 content-center font-medium">עדכון העמדות שלי</Link>
        </div>
      </div>
      <div className="wrap pt-8">
        <h2 className="text-heading">חוקים שלא מצאנו שבוטלו או הסתיימו ({standing.toLocaleString('he-IL')})</h2>
        <dl className={totals ? 'mt-3 grid grid-cols-2 gap-6 sm:grid-cols-3 lg:grid-cols-6' : 'mt-3 flex flex-wrap gap-x-6 gap-y-1'}>
          {OUTCOMES.filter((o) => counts[o] > 0).map((o) => (
            <div key={o} className={`flex ${totals ? 'flex-col-reverse justify-end' : 'flex-row-reverse items-baseline gap-1.5'}`}>
              <dt className="font-medium"><span aria-hidden>{VERDICTS[o].icon} </span>{VERDICTS[o].label}</dt>
              <dd className={totals ? 'text-4xl font-bold' : 'font-bold'}>{counts[o].toLocaleString('he-IL')}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3">
          ייתכן שחלקם שונו, בוטלו או פקעו מאז.
        </p>
        <div className="mt-1"><NotReviewed /></div>
        {pastDate > 0 && (
          <>
            <h2 className="mt-8 text-heading">חוקים שעבר התאריך שנקבע להם ({pastDate.toLocaleString('he-IL')})</h2>
            <p className="mt-1">
              ניתחנו אותם, אבל הם לא נספרים למעלה. ייתכן שחלקם הוארכו. <Link to="/laws?past=1" className="link">לכל החוקים שעבר התאריך שנקבע להם</Link>
            </p>
          </>
        )}
        {repealed > 0 && (
          <>
            <h2 className="mt-8 text-heading">חוקים שבוטלו ({repealed.toLocaleString('he-IL')})</h2>
            <p className="mt-1">
              ניתחנו אותם, אבל הם לא נספרים למעלה. <Link to="/laws?repealed=1" className="link">לכל החוקים שבוטלו</Link>
            </p>
          </>
        )}
        {voided > 0 && (
          <>
            <h2 className="mt-8 text-heading">חוקים שנפסלו בבג״ץ ({voided.toLocaleString('he-IL')})</h2>
            <p className="mt-1">
              ניתחנו אותם, אבל הם לא נספרים למעלה. <Link to="/laws?void=1" className="link">לכל החוקים שנפסלו בבג״ץ</Link>
            </p>
          </>
        )}
        {continued > 0 && (
          <>
            <h2 className="mt-8 text-heading">חוקים מהסדרים שכבר נספרו ({continued.toLocaleString('he-IL')})</h2>
            <p className="mt-1">
              הסדר שהוארך כמה פעמים, או שהפך לקבוע, נספר פעם אחת. ניתחנו גם את החוקים האלה, אבל הם לא נוספו לסיכום. <Link to="/laws?continued=1" className="link">לחוקים שלא נספרו</Link>
            </p>
          </>
        )}
        {lastNotAnalysed > 0 && (
          <p className={continued > 0 ? 'mt-1' : 'mt-8'}>
            {lastNotAnalysed === 1 ? 'חוק אחד שנספר הוארך או הפך לקבוע' : `${lastNotAnalysed.toLocaleString('he-IL')} חוקים שנספרו הוארכו או הפכו לקבועים`} בחוק מאוחר יותר שעוד לא ניתחנו.
          </p>
        )}
        {clearest.length > 0 && (
          <>
            <h2 className="mt-8 text-heading">חוקים בולטים, לכאן ולכאן</h2>
            <p className="mt-1"><ArrowLink /></p>
            <ul className="mt-3 divide-y divide-line border-t-2 border-ink">
              {clearest.map((r) => <LawRow key={r.law.id} {...r} summaries={summaries.data ?? (summaries.isError ? null : undefined)} />)}
            </ul>
            <h2 className="mt-4 text-heading">הנושאים שמאחורי זה</h2>
            <ul className="mt-2 grid gap-x-10 sm:grid-cols-2">
              {topics.map(({ axis, toward, away }) => (
                <li key={axis.key} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line py-1">
                  <Link className="link min-h-11 content-center" to={`/laws?topic=${axis.key}`}>{axis.name}</Link>
                  <span className="shrink-0 font-semibold">
                    <span><span aria-hidden>▲ </span>{toward} מתקרבים</span>{' '}
                    <span className="ms-3"><span aria-hidden>▼ </span>{away} מתרחקים</span>
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  )
}
