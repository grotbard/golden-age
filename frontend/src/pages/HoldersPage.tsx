import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { ListSkeleton, LoadError } from '../components/Notes'
import { Holders, MAY_LEAVE, NOT_ACTIVITY, RolesSource } from '../components/Roles'
import { ApiError } from '../lib/api'
import { formatDate } from '../lib/format'
import { useCommittee, useMinistry } from '../lib/queries'
import type { Committee, Ministry } from '../lib/types'
import { useTitle } from '../lib/useTitle'

export function CommitteePage() {
  const { id = '' } = useParams()
  const query = useCommittee(id)
  return (
    <Page query={query} missing="אין אצלנו ועדה בכתובת הזאת" note={NOT_ACTIVITY} about={(c: Committee) => (
      <>
        {c.name === 'הוועדה המסדרת' && (
          <p className="mt-2 max-w-2xl">הוועדה המסדרת פועלת בעיקר בתחילת הכנסת. סמכויות ועדת הכנסת היו בידיה רק עד שוועדת הכנסת נבחרה.</p>
        )}
        <p className="mt-2">הכנסת ה־{c.term}{c.parent && <> · ועדת משנה של <Link to={`/committees/${c.parent.id}`} className="link">{c.parent.name}</Link></>}</p>
        {c.subcommittees.length > 0 && (
          <details className="mt-3">
            <summary className="min-h-11 cursor-pointer content-center font-medium">ועדות משנה ({c.subcommittees.length})</summary>
            <ul>{c.subcommittees.map((s) => <li key={s.id}><Link to={`/committees/${s.id}`} className="link inline-block py-1.5">{s.name}</Link></li>)}</ul>
          </details>
        )}
      </>
    )} />
  )
}

export function MinistryPage() {
  const { id = '' } = useParams()
  return (
    <Page query={useMinistry(id)} missing="אין אצלנו משרד בכתובת הזאת" note={MAY_LEAVE} about={(m: Ministry) => (
      <>
        <p className="mt-2 max-w-2xl">זה השם האחרון של המשרד במאגר. ייתכן שבעבר נקרא אחרת, או שחלק מהתחומים שלו השתנו.</p>
        {!m.holders.some((h) => !h.end && h.kind !== 'deputy_minister') && (
          <p className="mt-2 max-w-2xl font-medium">
            לא רשום כעת שר במשרד הזה. ייתכן שהמשרד נסגר, או שתחומיו עברו למשרד אחר.
            {m.field_moved_to && <> <Link to={`/ministries/${m.field_moved_to.id}`} className="link">{m.field_moved_to.name}</Link></>}
          </p>
        )}
      </>
    )} />
  )
}

function Page<T extends Committee | Ministry>({ query: { data, error, refetch }, missing, note, about }: {
  query: { data?: T; error: unknown; refetch: () => Promise<unknown> }
  missing: string
  note: string
  about: (data: T) => ReactNode
}) {
  const gone = error instanceof ApiError && error.status === 404
  useTitle(gone ? 'הדף לא נמצא' : (data?.name ?? 'תפקידים'))
  if (error) {
    return (
      <div className="wrap py-16">
        <h1 className="text-title">{gone ? missing : 'הדף לא נטען'}</h1>
        {!gone && <LoadError text="לא הצלחנו לטעון את הדף. ייתכן שזו תקלה זמנית." onRetry={() => refetch()} />}
        <Link to="/legislators" className="link mt-5 inline-block min-h-11 content-center font-medium">לכל חברי הכנסת</Link>
      </div>
    )
  }
  if (!data) return <div className="wrap py-10"><h1 className="sr-only">תפקידים</h1><ListSkeleton /></div>
  return (
    <>
      <header className="bg-gold">
        <div className="wrap pb-7 pt-2">
          <Link to="/legislators" className="link inline-block min-h-11 content-center decoration-ink/60">לכל חברי הכנסת</Link>
          <h1 className="max-w-4xl text-title">{data.name}</h1>
          {about(data)}
        </div>
      </header>
      <div className="wrap pb-4">
        {data.holders.length === 0 && <p className="mt-8 text-lg">לא רשומים במאגר בעלי תפקידים.</p>}
        <Holders holders={data.holders} />
        {'gaps' in data && data.gaps.length > 0 && (
          <ul className="mt-6">
            {data.gaps.map((g) => <li key={g.start}>בין {formatDate(g.start)} ל־{formatDate(g.end)} {g.at_the_latest ? 'לא ידוע לנו על שר או ממלא מקום במשרד.' : 'לא רשום במאגר שר במשרד.'}</li>)}
          </ul>
        )}
        <p className="mt-6 text-sm text-ink-soft">{note}</p>
        <RolesSource checkedOn={data.checked_on} />
      </div>
    </>
  )
}
