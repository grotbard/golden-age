import type { ReactNode } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { AboutBasicLaw } from '../components/BasicLawLabel'
import { HowItWorks, LoadError, NotReviewed } from '../components/Notes'
import { OpenQuestionsBanner } from '../components/OpenQuestions'
import { Repeals } from '../components/RepealNotice'
import { EndedBanner } from '../components/RulingNotice'
import { mainTag, TwoViews } from '../components/TwoViews'
import { DirectionTags, TopicTags } from '../components/Tags'
import { VoteSection } from '../components/VoteSection'
import { VerdictBadge } from '../components/VerdictBadge'
import { ApiError } from '../lib/api'
import { groupDocuments, type NamedDoc, type Stage } from '../lib/documents'
import { isOlder } from '../lib/covered'
import { formatDate, formatFullDate } from '../lib/format'
import { directionsOf, inWords, OUR_SIDES, poleOf, sideMeans, SIDED, TOPICS, topicsOf } from '../lib/labels'
import { useAxes, useLaw } from '../lib/queries'
import { useSession } from '../lib/session'
import { splitTitle } from '../lib/title'
import type { Axis, Explanation, LawDetail, Positions, TagDetail } from '../lib/types'
import { useTitle } from '../lib/useTitle'
import { isDescribedAsPassed, voidedBy } from '../lib/validity'
import { computeVerdict } from '../lib/verdict'

export function LawPage() {
  const { id = '' } = useParams()
  const { data: law, error, refetch } = useLaw(id)
  // Back to the list with the search and topic it had.
  const list = `/laws${(useLocation().state as { search?: string } | null)?.search ?? ''}`
  const axes = useAxes()
  const { positions } = useSession()
  const missing = error instanceof ApiError && error.status === 404
  useTitle(missing ? 'החוק לא נמצא' : error ? 'החוק לא נטען' : law ? splitTitle(law.title).subject : 'חוק')

  if (error) {
    return (
      <div className="wrap py-16">
        <h1 className="text-title">{missing ? 'החוק לא נמצא' : 'החוק לא נטען'}</h1>
        {missing ? <p className="mt-3 text-lg">אין אצלנו חוק בכתובת הזאת.</p>
          : <LoadError text="לא הצלחנו לטעון את פרטי החוק. ייתכן שזו תקלה זמנית." onRetry={() => refetch()} />}
        <Link to={list} className="link mt-5 inline-block min-h-11 content-center font-medium">לכל החוקים</Link>
      </div>
    )
  }
  if (!law) return <Skeleton />

  const { subject } = splitTitle(law.title)
  const docs = groupDocuments(law.documents)
  const bare = !law.plain_summary && !law.official_summary
  const tag = mainTag(law.tags)
  const axis = axes.data?.find((a) => a.key === tag?.axis)

  return (
    <article>
      <EndedBanner law={law} />
      <OpenQuestionsBanner law={law} />
      <header className="bg-gold">
        <div className="wrap pb-6 pt-2">
          <Link to={list} className="link inline-block min-h-11 content-center decoration-ink/60">לכל החוקים</Link>
          <h1 className="max-w-4xl text-title">{subject}</h1>
          {topicsOf(law).length + law.tags.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-1.5"><DirectionTags lawId={law.id} tags={law.tags} all /><TopicTags topics={topicsOf(law)} /></div>
          )}
          {law.tags.length > 0 && <p className="mt-1.5 text-sm">תגיות הכיוון סומנו בבינה מלאכותית, ואדם עוד לא בדק אותן.</p>}
          {law.domains.length > 0 && law.domains_by === 'knesset' && <p className="mt-1.5 text-sm">הנושאים לפי הסיווג של הכנסת לחוק המקורי.</p>}
          {/* With an analysis, the page already says that it is by AI. */}
          {law.domains.length > 0 && law.domains_by === 'ai' && !law.analyzed_at && <p className="mt-1.5 text-sm">הנושאים נבחרו בבינה מלאכותית ועוד לא נבדקו.</p>}
          {law.our_topics?.includes('women') && (
            <p className="mt-1.5 max-w-4xl text-sm">הנושא „{TOPICS.women.name}” נבחר בבינה מלאכותית לפי כלל שלנו, לא בסיווג של הכנסת. {law.our_topic_reason}</p>
          )}
          <p className="mt-2 max-w-4xl">השם הרשמי: {law.title}</p>
          <p className="mt-1">
            {[law.published_at && `פורסם ב־${formatDate(law.published_at)}`, law.committee, law.initiative && `יוזמה ${law.initiative}`]
              .filter(Boolean).join(' · ')}
          </p>
        </div>
      </header>

      <div className="wrap grid gap-x-14 gap-y-12 pt-12 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="space-y-14">
          <AboutBasicLaw title={law.title} />
          <Repeals repeals={law.repeals} />
          <WhatChanges law={law} axes={axes.data ?? []} notReviewed={!positions && law.tags.length > 0 /* otherwise said beside the verdict */} />
          {/* With views, the same is said beside each result. */}
          {!positions && <Directions law={law} axes={axes.data ?? []} />}
          {/* Votes on older laws were never looked up. */}
          {!isOlder(law) && <VoteSection lawId={law.id} />}
          {/* With no summary, the law's path is the best account of it. */}
          {bare && <Path law={law} stages={docs.stages} wide />}
          {law.analyzed_at && <ForYou law={law} axes={axes.data ?? []} positions={positions} />}
          {axis && (
            <section>
              <h2 className="text-heading">שני צדדים של אותו חוק</h2>
              <p className="mb-5 mt-1 text-ink-soft">שתי עמדות לדוגמה, זהות לכל מי שנכנס לדף.</p>
              <TwoViews law={law} axis={axis} evidence={false /* the reasons are listed above */} />
            </section>
          )}
          {law.plain_summary && law.official_summary && (
            <details className="border-y border-line py-3">
              <summary className="min-h-11 cursor-pointer content-center text-lg font-semibold">התקציר הרשמי המלא</summary>
              <p className="max-w-[42rem] whitespace-pre-line pb-3 pt-2 font-law text-lg leading-relaxed">{law.official_summary}</p>
            </details>
          )}
        </div>
        <Sources law={law} docs={docs} showPath={!bare} />
      </div>
    </article>
  )
}

function WhatChanges({ law, axes, notReviewed }: { law: LawDetail; axes: Axis[]; notReviewed: boolean }) {
  const heading = isDescribedAsPassed(law) ? 'מה החוק שינה כשהתקבל' : 'מה משתנה'
  if (law.plain_summary) {
    return (
      <section>
        <h2 className="text-heading">{heading}</h2>
        <p className="mt-3 max-w-[42rem] text-xl leading-relaxed">{law.plain_summary}</p>
        <div className="mt-3 space-y-1">
          {notReviewed && <NotReviewed />}
          <p className="text-sm text-ink-soft">
            הטקסט נכתב בבינה מלאכותית ({law.analysis_model}) לפי התקציר הרשמי, ב־{formatDate(law.analyzed_at)}.{!notReviewed && <> <HowItWorks /></>}
          </p>
          <Corrected law={law} axes={axes} />
          {law.analysis_partial && (
            <p className="text-sm font-medium">הניתוח חלקי: חלק מהסימונים של המודל נפסלו בבדיקה האוטומטית.</p>
          )}
        </div>
      </section>
    )
  }
  if (law.official_summary) {
    return (
      <section>
        <h2 className="text-heading">{heading}, לפי התקציר הרשמי</h2>
        <p className="mt-3 max-w-[42rem] whitespace-pre-line font-law text-xl leading-relaxed">{law.official_summary}</p>
        <p className="mt-4 text-ink-soft">{isOlder(law) ? 'לא ניתחנו' : 'עוד לא ניתחנו'} את החוק הזה, ולכן אין כאן השוואה לעמדות.</p>
      </section>
    )
  }
  if (law.our_explanation) return <OurExplanation {...law.our_explanation} />
  if (law.repeals.length > 0) {
    return <p className="max-w-[42rem] text-ink-soft">הכנסת עוד לא פרסמה תקציר לחוק הזה. הנוסח המלא והדרך שעבר בכנסת נמצאים כאן בדף.</p>
  }
  if (isOlder(law)) {
    return (
      <section>
        <h2 className="text-heading">אין תקציר לחוק הזה</h2>
        <p className="mt-3 max-w-[42rem] text-xl leading-relaxed">
          במאגר של הכנסת אין תקציר לחוק הזה, ולכן אנחנו לא יכולים לומר כאן מה הוא שינה. {law.documents.length > 0 ? 'המסמכים הרשמיים' : 'הקישור לדף החוק באתר הכנסת'} כאן בדף.
        </p>
      </section>
    )
  }
  return (
    <section>
      <h2 className="text-heading">עוד אין תקציר לחוק הזה</h2>
      <p className="mt-3 max-w-[42rem] text-xl leading-relaxed">
        הכנסת עוד לא פרסמה תקציר, ובלעדיו אנחנו לא מנתחים את החוק ולא משווים אותו לעמדות. הנוסח המלא והדרך שעבר בכנסת נמצאים כאן בדף.
      </p>
    </section>
  )
}

/** What we changed in the AI's answer. No person did the check, so it says who did. */
function Corrected({ law, axes }: { law: LawDetail; axes: Axis[] }) {
  const left = (law.left_out_axes ?? []).map((key) => `„${axes.find((a) => a.key === key)?.name ?? key}”`)
  if (!law.text_corrected && !left.length) return null
  return (
    <p className="text-sm text-ink-soft">
      {[law.text_corrected && 'חלק מהטקסט תוקן', left.length > 0 && `${left.length > 1 ? 'תגיות הכיוון בתחומים' : 'תגית הכיוון בתחום'} ${left.join(', ')} ${left.length > 1 ? 'הוסרו' : 'הוסרה'}`]
        .filter(Boolean).join(', ו')} אחרי בדיקה נוספת, גם היא בבינה מלאכותית.
    </p>
  )
}

/** For an old law with no official summary. It must never look like one. */
function OurExplanation({ said, since, what_is_left, sources, checked_on }: Explanation) {
  const years = sources.map((s) => s.year)
  return (
    <section>
      <h2 className="text-heading">מה החוק קבע</h2>
      <p className="mt-2 max-w-[42rem] rounded bg-wash px-4 py-3 text-sm">
        ההסבר נכתב ונבדק בבינה מלאכותית לפי נוסח החוק, ב־{formatFullDate(checked_on)}. הוא אינו תקציר רשמי של הכנסת.
      </p>
      <p className="mt-4 max-w-[42rem] text-lg leading-relaxed">{said}</p>
      <h3 className="mt-7 text-xl font-semibold">{what_is_left ? 'מה נשאר ממנו' : 'מה השתנה מאז'}</h3>
      <p className="mt-2 max-w-[42rem] text-lg leading-relaxed">{since}</p>
      <p className="mt-6 font-medium">מקורות: החוקים כפי שפורסמו</p>
      <ul className="flex flex-wrap gap-x-5">
        {sources.map(({ year, url }, i) => {
          const sameYear = years.filter((y) => y === year).length > 1
          return <li key={url}><DocLink url={url}>{year}{sameYear && `, מסמך ${years.slice(0, i + 1).filter((y) => y === year).length}`}</DocLink></li>
        })}
      </ul>
    </section>
  )
}

const strength = (tag: TagDetail, axis: Axis | undefined) => [inWords(tag), poleOf(tag, axis)].filter(Boolean).join(': ')

/** Why the law has a tag. What the side means comes last, so that nobody reads it as something the law does. */
function Reason({ tag, axis }: { tag: TagDetail; axis: Axis | undefined }) {
  const means = sideMeans(axis, tag.direction)
  return (
    <>
      <p className="mt-1 text-ink-soft">{tag.explanation}</p>
      <blockquote className="mt-2 border-s-4 border-gold ps-4 font-law text-lg">„{tag.quote}”</blockquote>
      {means && <p className="mt-3 text-sm text-ink-soft">{means}</p>}
    </>
  )
}

/** Where the law moves things in each area, and why. */
function Directions({ law, axes }: { law: LawDetail; axes: Axis[] }) {
  const found = directionsOf(law.tags)
  if (!found.length) return null
  return (
    <section>
      <h2 className="text-heading">הכיוון של החוק בכל תחום</h2>
      <ul className="mt-4 divide-y divide-line border-y border-line">
        {found.map(({ tag }) => {
          const axis = axes.find((a) => a.key === tag.axis)
          return (
            <li key={tag.axis} className="py-5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><DirectionTags lawId={law.id} tags={[tag]} /><p className="font-semibold">{strength(tag, axis)}</p></div>
              <Reason tag={tag} axis={axis} />
            </li>
          )
        })}
      </ul>
      {found.some(({ tag }) => SIDED.has(tag.axis)) && <p className="mt-3 text-sm text-ink-soft">{OUR_SIDES}</p>}
    </section>
  )
}

function ForYou({ law, axes, positions }: { law: LawDetail; axes: Axis[]; positions: Positions | null }) {
  const heading = isDescribedAsPassed(law) ? 'החוק כפי שהתקבל, מול העמדות שלך' : 'מה זה אומר לגביך'
  const asPassed = isDescribedAsPassed(law) && (
    <p className="mt-1 text-ink-soft">{voidedBy(law) ? 'הניתוח מתאר את החוק לפני שנפסל בבג״ץ.' : law.repeal ? 'הניתוח מתאר את החוק לפני שבוטל.' : 'הניתוח מתאר את החוק כפי שהתקבל.'}</p>
  )
  if (law.tags.length === 0) {
    return (
      <section>
        <h2 className="text-heading">{heading}</h2>
        {asPassed}
        <p className="mt-3 text-lg">לא מצאנו לחוק הזה כיוון באף אחד מנושאי השאלון, ולכן אין כאן השוואה לעמדות.</p>
        <div className="mt-2"><NotReviewed /></div>
      </section>
    )
  }
  if (!positions) {
    return (
      <section className="flex flex-wrap items-center justify-between gap-4 rounded bg-wash p-5 sm:p-6">
        <div>
          <h2 className="text-heading">{heading}</h2>
          {asPassed}
          <p className="mt-1">עשר שאלות קצרות, בלי הרשמה, והתשובה תופיע כאן.</p>
        </div>
        <Link to="/views" className="btn-primary">לשאלון</Link>
      </section>
    )
  }
  const verdict = computeVerdict(law, positions)
  return (
    <section>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-heading">{heading}</h2>
        <VerdictBadge kind={verdict.kind} />
      </div>
      {asPassed}
      <ul className="mt-4 divide-y divide-line border-y border-line">
        {law.tags.map((tag) => {
          const axis = axes.find((a) => a.key === tag.axis)
          const points = verdict.contributions.find((c) => c.tag === tag)?.points
          return (
            <li key={tag.axis} className="py-5">
              <div className="flex flex-wrap justify-between gap-x-6 gap-y-3">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h3 className="font-semibold">{axis?.name}</h3><DirectionTags lawId={law.id} tags={[tag]} /></div>
                {points ? <p><VerdictBadge kind={points > 0 ? 'positive' : 'negative'} /></p>
                  : <p className="font-semibold text-ink-soft">{points === undefined ? 'לא נספר: דילגת על הנושא' : 'לא נספר: העמדה שלך באמצע'}</p>}
              </div>
              <p className="mt-1">{strength(tag, axis)}</p>
              <Reason tag={tag} axis={axis} />
            </li>
          )
        })}
      </ul>
      {law.tags.some((tag) => SIDED.has(tag.axis)) && <p className="mt-3 text-sm text-ink-soft">{OUR_SIDES}</p>}
      <div className="mt-3"><NotReviewed /></div>
    </section>
  )
}

function Sources({ law, docs, showPath }: { law: LawDetail; docs: ReturnType<typeof groupDocuments>; showPath: boolean }) {
  return (
    <aside aria-labelledby="sources" className="lg:border-s lg:border-line lg:ps-8">
      <h2 id="sources" className="text-heading">המקור הרשמי</h2>
      {docs.final && (
        <a className="btn-primary mt-4 w-full" href={docs.final.url} target="_blank" rel="noreferrer">הנוסח שפורסם ({docs.final.format})</a>
      )}
      <ul className="mt-3 space-y-1">
        {docs.unofficial && <li><DocLink url={docs.unofficial.url}>נוסח נוח לקריאה, לא רשמי ({docs.unofficial.format})</DocLink></li>}
        <li><DocLink url={law.source_url}>דף החוק באתר הכנסת</DocLink></li>
      </ul>

      {showPath && <div className="mt-8"><Path law={law} stages={docs.stages} /></div>}

      {docs.background.length > 0 && (
        <details className="mt-3 border-t border-line pt-3">
          <summary className="min-h-11 cursor-pointer content-center font-medium">חומרי רקע ({docs.background.length})</summary>
          <p className="text-sm text-ink-soft">הכנסת לא נותנת שמות לרוב המסמכים האלה, ולכן הם ממוספרים.</p>
          <ul className="mt-1 text-sm">
            {docs.background.map((d, n) => <li key={d.url}><DocLink url={d.url}>{n + 1}. {d.title} ({d.format})</DocLink></li>)}
          </ul>
        </details>
      )}
    </aside>
  )
}

function Path({ law, stages, wide = false }: { law: LawDetail; stages: Stage[]; wide?: boolean }) {
  if (stages.length === 0) return null
  const steps: Stage[] = [...stages, { name: 'פורסם כחוק', docs: [], more: [] }]
  // Side by side on a wide column, stacked on phones and in the sidebar.
  const row = wide ? 'sm:flex-1 sm:pb-0 sm:ps-0 sm:pt-7' : ''
  return (
    <section>
      <h2 className={wide ? 'text-heading' : 'font-semibold'}>הדרך בכנסת</h2>
      <ol className={`mt-3 ${wide ? 'sm:mt-5 sm:flex' : ''}`}>
        {steps.map((stage, i) => {
          const last = i === steps.length - 1
          return (
            <li key={stage.name} className={`relative pb-5 ps-7 ${row}`}>
              {!last && (
                <span aria-hidden className={`absolute bottom-0 start-[7px] top-3 w-0.5 bg-line ${wide ? 'sm:bottom-auto sm:end-0 sm:start-3 sm:top-[7px] sm:h-0.5 sm:w-auto' : ''}`} />
              )}
              <span aria-hidden className={`absolute start-0 top-1.5 h-4 w-4 rounded-full border-[3px] border-ink ${wide ? 'sm:top-0' : ''} ${last ? 'bg-gold' : 'bg-white'}`} />
              <span className="font-medium">{stage.name}</span>
              {last && law.published_at && <span className="block text-sm text-ink-soft">{formatDate(law.published_at)}</span>}
              <StageDocs {...stage} />
            </li>
          )
        })}
      </ol>
    </section>
  )
}

function StageDocs({ docs, more }: Stage) {
  const links = (list: NamedDoc[]) => list.map((d) => (
    <span key={d.url} className="block text-sm"><DocLink url={d.url}>{d.name} ({d.format})</DocLink></span>
  ))
  return (
    <>
      {links(docs)}
      {more.length > 0 && (
        <details className="text-sm">
          <summary className="min-h-8 cursor-pointer content-center">עוד גרסאות ({more.length})</summary>
          {links(more)}
        </details>
      )}
    </>
  )
}

const DocLink = ({ url, children }: { url: string; children: ReactNode }) => (
  <a className="link inline-block py-1" href={url} target="_blank" rel="noreferrer">{children}</a>
)

function Skeleton() {
  return (
    <div role="status" data-loading>
      <span className="sr-only">טוען את החוק</span>
      <div className="bg-gold"><div className="wrap space-y-4 py-9"><div className="h-10 w-2/3 rounded bg-ink/15" /><div className="h-5 w-1/3 rounded bg-ink/15" /></div></div>
      <div className="wrap space-y-4 motion-safe:animate-pulse pt-12"><div className="h-7 w-40 rounded bg-line" /><div className="h-5 max-w-2xl rounded bg-wash" /><div className="h-5 max-w-xl rounded bg-wash" /></div>
    </div>
  )
}
