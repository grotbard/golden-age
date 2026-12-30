import { useDeferredValue, useMemo, useState } from 'react'
import { Link, useLocation, useNavigationType, useSearchParams } from 'react-router'
import { Choices } from '../components/Choices'
import { KnessetSelect } from '../components/KnessetSelect'
import { MonthList } from '../components/MonthList'
import { ListSkeleton, LoadError, LOADING_LAWS, NoLawsYet, NotReviewed } from '../components/Notes'
import { LabelFilter, NO_TOPIC, ToneFilter, TopicFilter } from '../components/Tags'
import { VERDICTS } from '../components/VerdictBadge'
import { basicLaw } from '../lib/basicLaw'
import { isOlder, OLDER_IN_LIST } from '../lib/covered'
import { analysedOf, countLaws } from '../lib/format'
import { byScore, groupInWords, isOnSide, type Order, SCORES, SIDE_FILTERS, type SideFilter, TIE } from '../lib/score'
import { BASIC_LAW, ENDINGS, OUR_TOPIC_MORE, OUR_TOPIC_RULE, signed, toneOf, TOPIC_KEYS, topicsOf } from '../lib/labels'
import { type ByScore, readByScore, readOutcome, readPlace, writeByScore, writeOutcome, writePlace } from '../lib/listState'
import { useSummaries } from '../lib/queries'
import { useSession } from '../lib/session'
import { hasText, useRows } from '../lib/useRows'
import { historyEntry } from '../lib/useScroll'
import { useTitle } from '../lib/useTitle'
import { groupOf, voidedBy } from '../lib/validity'
import { OUTCOMES, type Outcome } from '../lib/verdict'

const PAGE = 30

export function LawsPage() {
  useTitle('כל החוקים')
  const { laws, rows, covered, topics, analysed, pastDate: analysedPast, repealed: analysedRepealed, voided: analysedVoid, continued: analysedContinued, counts, groups } = useRows()
  const summaries = useSummaries()
  const { positions, loading } = useSession()
  const entry = historyEntry(useLocation())
  const returning = useNavigationType() === 'POP'

  // Search and topic say nothing about the visitor, so they can be shared in the URL.
  const [params, setParams] = useSearchParams()
  const search = params.get('q') ?? ''
  const topic = params.get('topic') ?? ''
  const about = params.get('about') ?? ''
  const waiting = params.has('waiting')
  const repealed = params.has('repealed')
  const voided = params.has('void')
  const past = params.has('past')
  const continued = params.has('continued')
  const basic = params.has('basic')
  const knesset = params.get('knesset') ?? ''
  // The verdict filter does, so it never gets there.
  const [savedOutcome, setOutcome] = useState<Outcome | ''>(readOutcome)
  const outcome = positions && savedOutcome && counts[savedOutcome] > 0 ? savedOutcome : ''
  // Nor do these: which side someone looks for says something about them.
  const [chosenScore, setByScore] = useState<ByScore>(readByScore)
  // Nothing to choose from without an analysis.
  const { side, score, order }: ByScore = analysed > 0 ? chosenScore : { side: '', score: '', order: '' }
  const [unfolded, setUnfolded] = useState(Boolean(knesset || basic || repealed || voided || past || chosenScore.score))
  const [shown, setShown] = useState(() => (returning && readPlace(entry)?.shown) || PAGE)

  function filter(key: 'q' | 'about' | 'topic' | 'knesset' | 'basic' | 'repealed' | 'void' | 'past' | 'continued', value: string) {
    setShown(PAGE)
    setParams((p) => {
      if (value) p.set(key, value)
      else p.delete(key)
      return p
    }, { replace: true })
  }
  function filterOutcome(value: Outcome | '') {
    setShown(PAGE)
    setOutcome(value)
    writeOutcome(value)
  }
  function filterByScore(change: Partial<ByScore>) {
    setShown(PAGE)
    setByScore({ ...chosenScore, ...change })
    writeByScore({ ...chosenScore, ...change })
  }
  function clearFilters() {
    filterOutcome('')
    filterByScore({ side: '', score: '' })
    setParams({}, { replace: true })
  }

  const query = useDeferredValue(search)
  const matching = useMemo(() => {
    const words = query.trim().split(/\s+/).filter(Boolean)
    return rows.filter(({ law, verdict }) => {
      const text = summaries.data?.[law.id]
      const searched = `${law.title} ${text?.plain ?? text?.official ?? ''} ${law.committee ?? ''}`
      return (
        words.every((w) => searched.includes(w)) &&
        (!about || (about === NO_TOPIC ? topicsOf(law).length === 0 : topicsOf(law).some((d) => d === about))) &&
        (!topic || law.tags.some((t) => t.axis === topic)) &&
        // Counted apart, so an outcome never includes them.
        (!outcome || (verdict.kind === outcome && groups.get(law.id) === 'standing')) &&
        (!side || isOnSide(law, side)) &&
        (!score || String(law.score) === score) &&
        (!knesset || String(law.term) === knesset) &&
        (!basic || basicLaw(law.title)) &&
        (!repealed || law.repeal) &&
        (!voided || voidedBy(law)) &&
        (!past || groupOf(law) === 'past_date') &&
        (!continued || groups.get(law.id) === 'continued') &&
        (!waiting || (!isOlder(law) && (!summaries.data || !hasText(law, summaries.data))))
      )
    })
  }, [rows, summaries.data, query, about, topic, outcome, waiting, repealed, voided, past, continued, knesset, basic, groups, side, score])
  const found = useMemo(() => (order ? byScore(matching, order) : matching), [matching, order])

  const terms = useMemo(() => {
    const counts = new Map<number, number>()
    for (const { law } of rows) if (law.term !== null) counts.set(law.term, (counts.get(law.term) ?? 0) + 1)
    return counts
  }, [rows])
  const topicCounts = useMemo(() => {
    const counts: Record<string, number> = { [NO_TOPIC]: 0, ...Object.fromEntries(TOPIC_KEYS.map((key) => [key, 0])) }
    for (const { law } of rows) {
      const topics = topicsOf(law)
      for (const key of topics.length ? topics : [NO_TOPIC]) counts[key]++
    }
    return counts
  }, [rows])
  const sides = useMemo(() => (Object.keys(SIDE_FILTERS) as SideFilter[]).map((key) => ({ value: key, label: SIDE_FILTERS[key], tone: toneOf({ right: 1, none: 0, left: -1 }[key]), count: rows.filter((r) => isOnSide(r.law, key)).length })).filter((o) => o.count > 0), [rows])
  // The right on the right, as on the scale.
  const scores = useMemo(() => [...SCORES].reverse().map((one) => ({ value: String(one), label: signed(one), tone: toneOf(one), count: rows.filter((r) => r.law.score === one).length })).filter((o) => o.count > 0), [rows])
  const basicCount = useMemo(() => rows.filter((r) => basicLaw(r.law.title)).length, [rows])
  const repealedCount = covered.filter((r) => r.law.repeal).length
  const voidCount = covered.filter((r) => voidedBy(r.law)).length
  const pastCount = covered.filter((r) => groupOf(r.law) === 'past_date').length
  const labels = [
    { key: 'basic', name: 'חוקי יסוד', colour: BASIC_LAW, count: basicCount, chosen: basic },
    { key: 'repealed', name: 'חוקים שבוטלו', colour: ENDINGS.repealed.colour, count: repealedCount, chosen: repealed },
    { key: 'void', name: 'חוקים שנפסלו בבג״ץ', colour: ENDINGS.void.colour, count: voidCount, chosen: voided },
    { key: 'past', name: ENDINGS.past_date.name, colour: ENDINGS.past_date.colour, count: pastCount, chosen: past },
  ].filter((c) => c.count > 0)
  const folded = [knesset, basic, repealed, voided, past, score].filter(Boolean).length
  const first = Math.min(...terms.keys())
  const older = useMemo(() => found.some((r) => isOlder(r.law)), [found])
  const filtered = Boolean(search || about || topic || outcome || side || score || waiting || repealed || voided || past || continued || knesset || basic)
  const more = () => {
    writePlace(entry, { shown: shown + PAGE })
    setShown(shown + PAGE)
  }

  return (
    <div className="wrap py-10">
      <h1 className="text-title">כל החוקים</h1>
      <p className="mt-2 text-lg">החוקים שהתקבלו {terms.size > 0 && `מאז ${first === 1 ? 'הכנסת הראשונה' : `תחילת הכנסת ה־${first}`}, `}מהמאגר הרשמי של הכנסת.</p>
      <p className="mt-1 max-w-[42rem] text-ink-soft">כולל תיקונים לחוקים קיימים והארכות תוקף. זה לא מספר החוקים שבתוקף היום.</p>

      <div role="search" className="mt-5">
        <label htmlFor="search" className="font-medium">חיפוש חוק</label>
        <input id="search" type="search" className="mt-1.5 block min-h-11 w-full max-w-xl rounded border border-ink/60 px-4 py-2"
          value={search} onChange={(e) => filter('q', e.target.value)} />
      </div>
      {analysed > 0 && (
        <>
          <ToneFilter label="ימין או שמאל" value={side} onChange={(v) => filterByScore({ side: v as SideFilter | '' })} options={sides} />
          <p className="mt-1.5 text-sm text-ink-soft">חוק שהוא „{TIE}” מופיע בשני הצדדים. <Link to="/method#score" className="link">מה הציון אומר</Link></p>
        </>
      )}
      {topicCounts[NO_TOPIC] < rows.length && <TopicFilter value={about} counts={topicCounts} onChange={(v) => filter('about', v)} />}
      {about === 'women' && topicCounts.women > 0 && (
        <div className="mt-3 max-w-[42rem]">
          <p>{OUR_TOPIC_RULE}</p>
          <details>
            <summary className="link min-h-11 w-fit cursor-pointer content-center">איך נבחרו החוקים</summary>
            <p>{OUR_TOPIC_MORE}</p>
          </details>
        </div>
      )}

      {/* On a phone these are behind a button, so the laws come sooner. It says when any is on. */}
      {(terms.size > 1 || labels.length > 0) && (
        <button type="button" className="btn-quiet mt-4 w-full sm:hidden" aria-expanded={unfolded} aria-controls={analysed > 0 ? 'more-filters score-filter' : 'more-filters'} onClick={() => setUnfolded(!unfolded)}>
          {unfolded ? 'פחות סינון' : 'עוד סינון'}{folded > 0 && ` (${folded === 1 ? 'אחד פעיל' : `${folded} פעילים`})`}
        </button>
      )}
      <div id="more-filters" className={`${unfolded ? 'block' : 'hidden'} gap-x-8 sm:flex sm:flex-wrap`}>
        {terms.size > 1 && <KnessetSelect terms={terms} value={knesset} onChange={(v) => filter('knesset', v)} />}
        <LabelFilter choices={labels} onChange={(key, on) => filter(key as 'basic' | 'repealed' | 'void' | 'past', on ? '1' : '')} />
      </div>
      {/* Only the visitor's results count this way, so it isn't offered without them. */}
      {((positions && analysedContinued > 0) || continued) && (
        <Choices label="נספרים פעם אחת" value={continued ? '1' : ''} onChange={(v) => filter('continued', v)}
          options={[{ value: '1', label: 'חוקים מהסדרים שכבר נספרו', count: analysedContinued }]} />
      )}
      {topics.length > 0 && (
        <Choices label="נושאי השאלון" value={topic} onChange={(v) => filter('topic', v)}
          options={topics.map(({ axis, count }) => ({ value: axis.key, label: axis.name, count }))} />
      )}
      {analysed > 0 && (
        <>
          <div id="score-filter" className={unfolded ? '' : 'hidden sm:block'}>
            <ToneFilter label="ציון" value={score} onChange={(v) => filterByScore({ score: v })} options={scores} />
          </div>
          <div className="mt-5 sm:w-64">
            <label htmlFor="order" className="font-medium">סדר</label>
            <select id="order" value={order} onChange={(e) => filterByScore({ order: e.target.value as Order | '' })}
              className="mt-1.5 block min-h-11 w-full rounded border border-ink/60 bg-white px-3 py-2">
              <option value="">מהחדש לישן</option>
              <option value="left">לפי הציון, משמאל לימין</option>
              <option value="right">לפי הציון, מימין לשמאל</option>
            </select>
          </div>
        </>
      )}
      {positions && analysed > 0 ? (
        <>
          <Choices label="מול העמדות שלי" value={outcome} onChange={(v) => filterOutcome(v as Outcome | '')}
            options={OUTCOMES.filter((o) => counts[o] > 0).map((o) => ({ value: o, label: `${VERDICTS[o].icon} ${VERDICTS[o].label}`, count: counts[o] }))} />
          {analysedRepealed + analysedVoid + analysedPast + analysedContinued > 0 && <p className="mt-1.5 text-sm text-ink-soft">חוקים שבוטלו, שנפסלו בבג״ץ או שעבר התאריך שנקבע להם לא נספרים כאן. חוק שהוארך כמה פעמים נספר פעם אחת.</p>}
        </>
      ) : !loading && !positions && analysed > 0 && (
        <p className="mt-5"><Link to="/views" className="link font-medium">עשר שאלות קצרות</Link>, וליד כל חוק שניתחנו יופיע אם הוא מתקרב לעמדות שלך.</p>
      )}

      {laws.isError ? (
        <LoadError text="לא הצלחנו לטעון את החוקים." onRetry={() => laws.refetch()} />
      ) : !laws.data ? (
        <ListSkeleton text={LOADING_LAWS} />
      ) : rows.length === 0 ? (
        <NoLawsYet />
      ) : (
        <>
          <div className="mt-8 flex flex-wrap items-baseline gap-x-5">
            <p role="status" className="text-lg font-semibold">
              {countLaws(found.length)}{waiting && ' שממתינים לתקציר'}
            </p>
            {filtered && found.length > 0 && <button className="link min-h-11" onClick={clearFilters}>ניקוי הסינון</button>}
          </div>
          <p className="text-ink-soft">
            {analysed === 0 ? 'עדיין לא ניתחנו את החוקים.'
              : analysed < covered.length && analysedOf(analysed, covered.length)}
          </p>
          {analysed > 0 && <NotReviewed />}
          {older && <p className="mt-2 max-w-[42rem] font-medium">{OLDER_IN_LIST}</p>}
          {summaries.isError && <LoadError text="התקצירים לא נטענו." onRetry={() => summaries.refetch()} />}

          {found.length === 0 ? (
            <div className="mt-8 border-t-2 border-ink py-8">
              <h2 className="text-heading">אין חוקים שמתאימים לסינון</h2>
              <p className="mt-2">
                {search ? `לא מצאנו את „${search}” בשם החוק, בתקציר או בשם הוועדה${about || topic || outcome || side || score || waiting || repealed || voided || past || continued || knesset || basic ? ', יחד עם שאר הסינון' : ''}.` : 'אין חוק שמתאים לכל הבחירות יחד.'}
              </p>
              <button className="btn-primary mt-5" onClick={clearFilters}>ניקוי הסינון</button>
            </div>
          ) : (
            <MonthList rows={found.slice(0, shown)} showOutcome={Boolean(outcome)} headingOf={order ? ({ law }) => groupInWords(law) : undefined}
              summaries={summaries.data ?? (summaries.isError ? null : undefined)} />
          )}
          {found.length > shown && (
            <button className="btn-quiet mt-6 w-full" onClick={more}>
              עוד {countLaws(Math.min(PAGE, found.length - shown))}
            </button>
          )}
        </>
      )}
    </div>
  )
}
