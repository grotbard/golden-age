import { Link, useParams, useSearchParams } from 'react-router'
import { LawRow } from '../components/LawRow'
import { ListSkeleton, LoadError, LOADING_LAWS } from '../components/Notes'
import { countLaws, formatDate } from '../lib/format'
import { useSummaries, useTrends } from '../lib/queries'
import { measures } from '../lib/trends'
import { useRows } from '../lib/useRows'
import { useTitle } from '../lib/useTitle'

/** The laws behind one number of the trends page: all of them, and no others. */
export function TrendListPage() {
  const { chart: chartKey, measure: key } = useParams()
  const promised = useSearchParams()[0].get('n')
  const trends = useTrends()
  const summaries = useSummaries()
  const { laws, rows } = useRows()

  const chart = trends.data?.charts.find((c) => c.key === chartKey)
  const measure = chart && measures(chart).find((m) => m.key === key && m.laws)
  const title = measure?.list_title ?? (trends.data ? 'הרשימה הזאת כבר לא קיימת' : 'רשימת חוקים')
  useTitle(title)

  const back = <Link to="/trends" className="link inline-block min-h-11 content-center">לתמונת המצב</Link>
  if (trends.isError || laws.isError) {
    return (
      <div className="wrap py-10">
        {back}
        <LoadError text="לא הצלחנו לטעון את הרשימה." onRetry={() => Promise.all([trends.refetch(), laws.refetch()])} />
      </div>
    )
  }
  if (!trends.data || !laws.data) return <div className="wrap py-10">{back}<ListSkeleton text={LOADING_LAWS} /></div>
  if (!measure) {
    return (
      <div className="wrap py-10">
        {back}
        <h1 className="text-title">{title}</h1>
        <p className="mt-3 text-lg">הנתונים השתנו מאז שהקישור נוצר, או שהכתובת שגויה. המספרים העדכניים נמצאים בתמונת המצב.</p>
      </div>
    )
  }

  const byId = new Map(rows.map((row) => [row.law.id, row]))
  const found = (measure.laws ?? []).flatMap((id) => byId.get(id) ?? [])
  const changed = promised !== null && promised !== String(measure.count)
  return (
    <div className="wrap py-10">
      {back}
      <h1 className="max-w-4xl text-title">{title}</h1>
      <p role="status" className="mt-3 text-lg font-semibold">{measure.count > 0 ? countLaws(found.length) : 'אין חוקים'}</p>
      {trends.data.as_of && <p className="text-ink-soft">הנתונים נכונים ל־{formatDate(trends.data.as_of)}.</p>}
      {measure.list_about && <p className="mt-3 max-w-2xl">{measure.list_about}</p>}
      {changed && (
        <p className="mt-4 max-w-2xl border-s-4 border-gold ps-4">
          הנתונים השתנו מאז שהקישור הזה נוצר, ולכן מספר החוקים כאן שונה מהמספר שהיה בו.
        </p>
      )}
      <h2 className="sr-only">החוקים</h2>
      <ul className="mt-8 divide-y divide-line border-t-2 border-ink">
        {found.map((row) => (
          <LawRow key={row.law.id} {...row} votedOn={trends.data.voted_on[row.law.id]} fullCommittee={chartKey === 'committees'}
            summaries={summaries.data ?? (summaries.isError ? null : undefined)} />
        ))}
      </ul>
    </div>
  )
}
