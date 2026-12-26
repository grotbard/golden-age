import { Link, useParams } from 'react-router-dom'
import { VerdictBadge } from '../components/VerdictBadge'
import { formatDate, useAxes, useLaw } from '../lib/queries'
import { useSession } from '../lib/session'
import { computeVerdict } from '../lib/verdict'

export function LawPage() {
  const { id = '' } = useParams()
  const { data: law, isPending } = useLaw(id)
  const axes = useAxes()
  const { positions } = useSession()

  if (isPending) return <p>טוען…</p>
  if (!law) return <p role="alert">החוק לא נמצא. <Link className="underline" to="/">לכל החוקים</Link></p>

  const verdict = computeVerdict(law, positions ?? {})
  return (
    <article className="space-y-6">
      <header>
        <Link to="/" className="text-sm underline">לכל החוקים</Link>
        <h1 className="mt-3 text-3xl font-bold">{law.title}</h1>
        <p className="mt-2 text-ink/75">
          {[formatDate(law.published_at), law.committee, law.initiative && `יוזמה: ${law.initiative}`]
            .filter(Boolean).join(' · ')}
        </p>
      </header>

      {law.plain_summary && (
        <section>
          <h2 className="text-xl font-bold">בקצרה</h2>
          <p className="mt-2 text-lg">{law.plain_summary}</p>
        </section>
      )}

      <section className="card">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-bold">מה זה אומר לגביך</h2>
          {(positions || !law.analyzed_at) && <VerdictBadge kind={verdict.kind} />}
        </div>
        {!law.analyzed_at && <p className="mt-3">עוד לא ניתחנו את החוק הזה. אפשר לקרוא את התקציר והמסמכים הרשמיים.</p>}
        {law.analyzed_at && law.tags.length === 0 && <p className="mt-3">לא מצאנו בחוק שינוי באף אחד מהנושאים שבשאלון.</p>}
        {!positions && law.tags.length > 0 && (
          <p className="mt-3">כדי לקבל תשובה אישית, <Link to="/views" className="underline">מלאו את השאלון</Link>.</p>
        )}
        <ul className="mt-4 divide-y divide-line">
          {law.tags.map((tag) => {
            const axis = axes.data?.find((a) => a.key === tag.axis)
            const points = verdict.contributions.find((c) => c.tag === tag)?.points
            return (
              <li key={tag.axis} className="py-4">
                <p className="font-bold">{axis?.name}</p>
                <p>
                  {Math.abs(tag.direction) === 2 ? 'שינוי מרכזי' : 'שינוי מוגבל'} לכיוון:{' '}
                  {tag.direction > 0 ? axis?.positive_pole : axis?.negative_pole}
                </p>
                <p className="mt-1">{tag.explanation}</p>
                <blockquote className="mt-2 border-s-2 border-line ps-3 text-ink/75">
                  „{tag.quote}” <span className="text-sm">(מתוך התקציר הרשמי)</span>
                </blockquote>
                {positions && (
                  <p className="mt-2 text-sm font-medium">
                    {points === undefined ? 'לא נספר: אין לך עמדה בנושא'
                      : points > 0 ? 'מתקרב לעמדה שלך'
                      : points < 0 ? 'מתרחק מהעמדה שלך' : 'העמדה שלך ניטרלית'}
                  </p>
                )}
              </li>
            )
          })}
        </ul>
        {law.analyzed_at && (
          <p className="text-sm text-ink/75">
            התקציר והסיווג נוצרו בבינה מלאכותית ({law.analysis_model}) ועלולים לטעות.{' '}
            <Link to="/method" className="underline">איך זה עובד</Link>
          </p>
        )}
      </section>

      <section>
        <h2 className="text-xl font-bold">המקור הרשמי</h2>
        {law.official_summary
          ? <p className="mt-2 whitespace-pre-line">{law.official_summary}</p>
          : <p className="mt-2">הכנסת לא פרסמה תקציר לחוק הזה.</p>}
        <ul className="mt-4 space-y-1">
          <li><a className="underline" href={law.source_url} target="_blank" rel="noreferrer">דף החוק באתר הכנסת</a></li>
          {law.documents.map((d) => (
            <li key={d.url}><a className="underline" href={d.url} target="_blank" rel="noreferrer">{d.title} ({d.format})</a></li>
          ))}
        </ul>
      </section>
    </article>
  )
}
