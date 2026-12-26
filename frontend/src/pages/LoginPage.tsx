import { useEffect, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { LoadError } from '../components/Notes'
import { googleLoginUrl } from '../lib/api'
import { clearListState } from '../lib/listState'
import { readReturn } from '../lib/returnTo'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

const MESSAGES: Record<string, string> = {
  cancelled: 'הכניסה עם Google בוטלה.',
  failed: 'הכניסה עם Google לא הצליחה. אפשר לנסות שוב.',
}

/** Google sends the visitor back here too, and the server says how it ended in ?login=. */
export function LoginPage() {
  useTitle('כניסה')
  const { user, loading, googleEnabled, reload } = useSession()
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
      <h1 className="text-title">כניסה</h1>
      <p className="mt-2 text-lg">עם חשבון אפשר לשמור את העמדות שלך ולראות אותן בכל מכשיר.</p>
      {message && <p role="alert" className="mt-6 rounded bg-wash p-4 font-medium">{message}</p>}
      <div className="mt-6 rounded border border-line p-5 sm:p-6">
        {loading ? <p role="status" data-loading>טוען</p>
          : googleEnabled === null ? <LoadError text="לא הצלחנו לבדוק אם אפשר להיכנס כרגע." onRetry={reload} byHand />
          : googleEnabled ? <Google />
          : <p>הכניסה לחשבון עוד לא זמינה. האתר עובד במלואו גם בלי חשבון.</p>}
      </div>
      <Link to={back} className="btn-quiet mt-4 w-full justify-center text-center">להמשיך בלי חשבון</Link>
    </div>
  )
}

function Google() {
  return (
    <>
      <a className="btn-primary w-full justify-center text-center" href={googleLoginUrl}>כניסה עם Google</a>
      <p className="mt-4 text-ink-soft">
        אנחנו שומרים מ־Google רק את השם והאימייל שלך. את העמדות שלך אנחנו לא מוסרים ל־Google. הכניסה לא שומרת אותן: הן נשמרות בחשבון רק אם ביקשת.
      </p>
    </>
  )
}
