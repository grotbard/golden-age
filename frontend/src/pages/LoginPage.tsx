import { useEffect, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { Notice } from '../components/Consent'
import { LoadError } from '../components/Notes'
import { joinUrl } from '../lib/api'
import { goWithout } from '../lib/browserViews'
import { formatDate } from '../lib/format'
import { clearListState } from '../lib/listState'
import { readReturn } from '../lib/returnTo'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

const MESSAGES: Record<string, string> = {
  cancelled: 'הכניסה עם Google בוטלה.',
  failed: 'הכניסה עם Google לא הצליחה. אפשר לנסות שוב.',
  read_first: 'עוד לא נכנסת. הנוסח שכאן התעדכן, או שעוד לא אישרת אותו. אפשר לקרוא אותו וללחוץ שוב על „להמשיך עם Google”.',
}

const WITH_ACCOUNT = [
  'לענות על השאלון ולראות תוצאות',
  'לראות אותן בכל מכשיר',
  // Only a plan: without a mail service, remove this line.
  'עדכון באימייל על חוקים חדשים (בקרוב, ורק למי שיבקש)',
]
const WITHOUT_ACCOUNT = ['לענות על השאלון ולראות תוצאות', 'רק בדפדפן הזה', 'בלי למסור לנו שם או אימייל']

function Way({ title, gives }: { title: string; gives: string[] }) {
  return (
    <section>
      <h2 className="font-semibold">{title}</h2>
      <ul className="mt-1 list-disc space-y-1 ps-5 text-sm">{gives.map((line) => <li key={line}>{line}</li>)}</ul>
    </section>
  )
}

/** Google sends the visitor back here too, and the server says how it ended in ?login=. */
export function LoginPage() {
  useTitle('הצטרפות או כניסה')
  const { user, loading, config, googleEnabled, reload } = useSession()
  const [params, setParams] = useSearchParams()
  const [outcome, setOutcome] = useState(params.get('login'))
  const [back] = useState(readReturn)

  useEffect(() => {
    if (!params.has('login')) return
    setOutcome(params.get('login'))
    // The filters may be of whoever used this tab before.
    if (params.get('login') === 'ok') clearListState()
    setParams({}, { replace: true })
  }, [params, setParams])

  if (user) return <Navigate to={back} replace />
  // Google agreed, but the browser refused our cookie.
  const message = googleEnabled && !loading && outcome ? MESSAGES[outcome] ?? MESSAGES.failed : ''
  return (
    <div className="wrap max-w-lg py-10">
      <h1 className="text-title">הצטרפות או כניסה</h1>
      {googleEnabled && !loading && (
        <div className="mt-4 grid grid-cols-2 gap-4">
          <Way title="עם חשבון" gives={WITH_ACCOUNT} />
          <Way title="בלי חשבון" gives={WITHOUT_ACCOUNT} />
        </div>
      )}
      {config?.emptied_at && (
        <p className="mt-6 rounded bg-wash p-4">
          ב־{formatDate(config.emptied_at)} מחקנו את כל החשבונות ואת התשובות שהיו שמורות בהם. האתר שוחזר מגיבוי, ולא יכולנו לדעת מי ביקשו בינתיים להימחק. אפשר להצטרף שוב.
        </p>
      )}
      {message && <p role="alert" className="mt-6 rounded bg-wash p-4 font-medium">{message}</p>}
      {googleEnabled && !loading && <a href="#joining" className="link mt-4 inline-flex min-h-11 items-center">לפני ההצטרפות: מה נשמר ולמה</a>}
      <div className="mt-2">
        {loading ? <p role="status" data-loading>טוען</p>
          : googleEnabled === null ? <LoadError text="לא הצלחנו לבדוק אם אפשר להיכנס כרגע." onRetry={reload} byHand />
          : googleEnabled ? (
            <>
              <p id="agreeing" className="mb-3">{config?.joining}</p>
              <a className="btn-primary w-full justify-center text-center" href={joinUrl(config?.joining_version ?? null)} aria-describedby="agreeing">להמשיך עם Google</a>
            </>
          )
          : <p>ההצטרפות עוד לא פתוחה. האתר עובד במלואו גם בלי חשבון.</p>}
      </div>
      {/* Beside the other choice, not under the long text. */}
      <Link to={back} className="btn-quiet mt-3 w-full justify-center text-center" onClick={() => goWithout(true)}>להמשיך בלי חשבון</Link>
      {!googleEnabled && <p className="mt-2 text-sm text-ink-soft">בלי חשבון, התשובות לשאלון נשמרות רק בדפדפן הזה.</p>}
      {googleEnabled && config && (
        <section id="joining" tabIndex={-1} className="outline-none mt-8 border-t border-line pt-5">
          <h2 className="font-semibold">מה נשמר ולמה</h2>
          <p className="mt-2">אם עוד אין לך חשבון, הוא ייפתח בלחיצה על „להמשיך עם Google”.</p>
          <Notice lines={config.notice} />
          <p className="mt-3">ההצטרפות לא שומרת את התשובות לשאלון: על זה שואלים בנפרד.</p>
        </section>
      )}
    </div>
  )
}
