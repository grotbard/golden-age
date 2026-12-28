import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { ListSkeleton, LoadError } from '../components/Notes'
import { api, ApiError, googleLoginUrl } from '../lib/api'
import { formatDate, formatMoment } from '../lib/format'
import { useAxes } from '../lib/queries'
import { rememberReturn } from '../lib/returnTo'
import { useSession } from '../lib/session'
import type { Everything } from '../lib/types'
import { useTitle } from '../lib/useTitle'
import { answerLabel } from './ViewsPage'

/** Everything that is kept about whoever is signed in, and every way to change or delete it. */
export function AccountPage() {
  useTitle('החשבון שלי')
  const { loading, user, epoch } = useSession()
  if (loading) return <div className="wrap max-w-3xl py-10"><h1 className="text-title">החשבון שלי</h1><ListSkeleton /></div>
  if (!user) return <Navigate to="/login" replace />
  return <Account key={`${user.id}-${epoch}`} />
}

function Account() {
  const session = useSession()
  const navigate = useNavigate()
  const axes = useAxes().data ?? []
  // Not among the queries, which outlive a sign-out.
  const [all, setAll] = useState<Everything | null>()
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [signInAgain, setSignInAgain] = useState(false)
  const load = () => api.get<Everything>('/api/auth/me/everything').then(setAll, () => setAll(null))
  useEffect(() => { void load() }, [])

  async function run(action: () => Promise<unknown>, then?: () => void) {
    setStatus('')
    setError('')
    try {
      await action()
      then?.()
    } catch (err) {
      // From deleting the account, which can't be undone.
      if (err instanceof ApiError && err.message === 'Sign in again') setSignInAgain(true)
      else setError('הפעולה לא הושלמה. כדאי לנסות שוב.')
    }
  }

  const { positions } = session
  return (
    <div className="wrap max-w-3xl py-10">
      <h1 className="text-title">החשבון שלי</h1>
      <p className="mt-2 text-lg">זה כל מה ששמור אצלנו עליך.</p>
      {all === undefined ? <ListSkeleton /> : all === null ? <LoadError text="לא הצלחנו לטעון את פרטי החשבון." onRetry={load} byHand /> : (
        <>
          <section className="mt-8 border-t-2 border-ink pt-5">
            <h2 className="text-heading">פרטים</h2>
            <dl className="mt-3 grid gap-x-6 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-ink-soft">שם</dt><dd>{all.full_name || 'אין'}</dd>
              <dt className="text-ink-soft">אימייל</dt><dd className="break-words">{all.email ? <bdi>{all.email}</bdi> : 'אין'}</dd>
              {all.phone && <><dt className="text-ink-soft">טלפון</dt><dd><bdi>{all.phone}</bdi></dd></>}
              <dt className="text-ink-soft">הצטרפות</dt><dd>{formatDate(all.joined_at)}{all.signs_in_with_google && ', עם Google'}</dd>
            </dl>
            {all.signs_in_with_google && <p className="mt-3 text-sm text-ink-soft">שמור גם המספר הפנימי שלך ב־Google, שלפיו מזהים אותך בכניסה. השם והאימייל מגיעים מ־Google ומתעדכנים בכל כניסה. כדי לתקן אותם, צריך לשנות אותם שם ולהיכנס שוב.</p>}
          </section>

          <section className="mt-10 border-t-2 border-ink pt-5">
            <h2 className="text-heading">התשובות לשאלון</h2>
            {!all.answers ? <p className="mt-3">אין תשובות שמורות בחשבון.</p>
              : !all.answers.positions ? <p className="mt-3">יש תשובות שמורות, אבל אי אפשר לקרוא אותן יותר, גם לא אצלנו.</p> : (
                <dl className="mt-3 space-y-3">
                  {axes.filter((a) => all.answers!.positions![a.key]).map((a) => (
                    <div key={a.key}><dt className="font-medium">{a.statement}</dt><dd>{answerLabel(a, all.answers!.positions![a.key])}</dd></div>
                  ))}
                </dl>
              )}
            {all.answers && <p className="mt-3 text-sm text-ink-soft">נשמרו לאחרונה ב־{formatMoment(all.answers.updated_at)}.</p>}
            <Link to="/views" className="btn-quiet mt-4">{all.answers?.positions ? 'שינוי התשובות' : 'לשאלון'}</Link>
          </section>

          <section className="mt-10 border-t-2 border-ink pt-5">
            <h2 className="text-heading">ההסכמות</h2>
            {!all.consents.some((c) => c.kind === 'answers') && <p className="mt-3">לא נתת הסכמה לשמור תשובות.</p>}
            {all.consents.length > 0 && (
              <ul className="mt-3 space-y-1">
                {all.consents.map((c) => (
                  <li key={c.kind + c.given_at}>
                    {c.kind === 'joining' ? 'פתיחת החשבון' : 'שמירת התשובות'}: ניתנה ב־{formatMoment(c.given_at)}{c.withdrawn_at && `, בוטלה ב־${formatMoment(c.withdrawn_at)}`}
                  </li>
                ))}
              </ul>
            )}
            {all.answers && (
              <>
                <p className="mt-3">ביטול ההסכמה מוחק את התשובות מהחשבון.{positions && ' הן יישארו בדפדפן הזה.'}</p>
                <button className="btn-quiet mt-3" onClick={() => {
                  if (session.question === 'differ' && !confirm('בדפדפן הזה יש תשובות אחרות. התשובות מהחשבון יחליפו אותן. להמשיך?')) return
                  void run(() => (positions ? session.savePositions(positions, null) : session.clearPositions()),
                  () => { setStatus('ההסכמה בוטלה, והתשובות נמחקו מהחשבון.'); void load() })
                }}>
                  ביטול ההסכמה ומחיקת התשובות
                </button>
              </>
            )}
          </section>

          <section className="mt-10 border-t-2 border-ink pt-5">
            <h2 className="text-heading">יציאה ומחיקה</h2>
            <div className="mt-4 flex flex-wrap gap-3">
              <button className="btn-quiet" onClick={() => void run(session.logoutEverywhere)}>יציאה מכל המכשירים</button>
              <button className="btn-quiet" onClick={() => {
                if (confirm('למחוק את החשבון ואת כל מה ששמור בו? אי אפשר לבטל את המחיקה.')) void run(session.deleteAccount, () => navigate('/'))
              }}>מחיקת החשבון</button>
            </div>
            {session.config && session.config.notice.length > 0 && <p className="mt-3 text-sm text-ink-soft">{session.config.notice.at(-1)}</p>}
            {signInAgain && (
              <p role="alert" className="mt-3 font-medium">
                החשבון עוד לא נמחק. אי אפשר לבטל מחיקה, ולכן צריך להיכנס שוב ואז ללחוץ על „מחיקת החשבון” תוך 10 דקות.{' '}
                <a className="link" href={googleLoginUrl} onClick={() => rememberReturn('/account')}>כניסה עם Google</a>
              </p>
            )}
          </section>
        </>
      )}
      <p role="status" className="mt-4 font-medium empty:hidden">{status}</p>
      {error && <p role="alert" className="mt-4 font-medium">{error}</p>}
    </div>
  )
}
