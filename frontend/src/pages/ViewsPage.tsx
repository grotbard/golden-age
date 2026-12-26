import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { LoadError } from '../components/Notes'
import { SignInLink } from '../components/SignInLink'
import { ApiError, googleLoginUrl } from '../lib/api'
import { useAxes } from '../lib/queries'
import { rememberReturn } from '../lib/returnTo'
import { useSession } from '../lib/session'
import type { Axis, Position, Positions } from '../lib/types'
import { useTitle } from '../lib/useTitle'

const ANSWERS = [
  { value: 2, label: 'מאוד בעד' },
  { value: 1, label: 'די בעד' },
  { value: 0, label: 'באמצע' },
  { value: -1, label: 'די נגד' },
  { value: -2, label: 'מאוד נגד' },
]

export function ViewsPage() {
  useTitle('העמדות שלי')
  const { loading, user, question, accountFailed, epoch } = useSession()
  const axes = useAxes()
  return (
    <div className="wrap max-w-3xl py-10">
      <h1 className="text-title">העמדות שלי</h1>
      <p className="mt-2 text-lg">מה דעתך על כל משפט? אפשר לדלג. נושא שדילגת עליו לא ישפיע על התוצאות.</p>
      {axes.isError ? <LoadError text="לא הצלחנו לטעון את השאלון." onRetry={() => axes.refetch()} />
        : loading || !axes.data ? <Skeleton />
        // First the question or the error above the page: an empty form here could replace saved views.
        : question === 'ask' ? <p className="mt-6 rounded bg-wash p-5">כדי להמשיך, צריך קודם לענות על השאלה שבראש העמוד.</p>
        : accountFailed ? null
        : <Questionnaire key={`${user?.id}-${epoch}`} axes={axes.data} />}
    </div>
  )
}

function Questionnaire({ axes }: { axes: Axis[] }) {
  const session = useSession()
  const navigate = useNavigate()
  const [draft, setDraft] = useState<Positions>(session.positions ?? {})
  const [consent, setConsent] = useState(session.savedToAccount)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [signInAgain, setSignInAgain] = useState(false)
  const answered = axes.filter((a) => draft[a.key]).length

  async function run(action: () => Promise<void>, then?: () => void) {
    setError('')
    setStatus('')
    try {
      await action()
      then?.()
    } catch (err) {
      // From deleting the account, which can't be undone.
      if (err instanceof ApiError && err.message === 'Sign in again') setSignInAgain(true)
      else setError('הפעולה לא הושלמה. כדאי לנסות שוב.')
    }
  }
  function answer(axis: string, view: Position | undefined) {
    const { [axis]: _, ...rest } = draft
    setDraft(view ? { ...rest, [axis]: view } : rest)
  }

  return (
    <form onSubmit={(e) => {
      e.preventDefault()
      if (session.question === 'differ' && !consent && !confirm('בדפדפן הזה יש תשובות אחרות. השמירה תחליף אותן. להמשיך?')) return
      void run(() => session.savePositions(draft, Boolean(session.user) && consent), () => navigate('/'))
    }}>
      {!session.user && session.googleEnabled && (
        <p className="mt-2">כבר שמרת עמדות בחשבון? <SignInLink className="link">כניסה</SignInLink></p>
      )}

      <div className="sticky top-0 z-10 -mx-4 mt-6 border-b border-line bg-white px-4 py-3">
        <p role="status" className="text-sm font-medium">ענית על {answered} מתוך {axes.length}</p>
        <div aria-hidden className="mt-2 h-2 rounded-full bg-line">
          <div className="h-2 rounded-full bg-ink transition-[width]" style={{ width: `${(answered / axes.length) * 100}%` }} />
        </div>
      </div>

      <div className="divide-y divide-line">
        {axes.map((axis) => <Question key={axis.key} axis={axis} view={draft[axis.key]} onAnswer={(v) => answer(axis.key, v)} />)}
      </div>

      <div className="mt-4 rounded bg-wash p-5 sm:p-6">
        {session.user ? (
          <label className="flex items-start gap-3">
            <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-ink" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>אני מאשר/ת לשמור בחשבון את העמדות הפוליטיות שלי. בלי אישור הן יישמרו רק בדפדפן הזה.</span>
          </label>
        ) : (
          <p>התשובות נשמרות רק בדפדפן הזה ולא נשלחות אלינו.</p>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button className="btn-primary" disabled={answered === 0}>שמירה והצגת התוצאות</button>
          {session.positions && (
            <button type="button" className="btn-quiet" onClick={() => void run(session.clearPositions, () => {
              setDraft({})
              setConsent(false)
              setStatus('העמדות נמחקו.')
            })}>
              מחיקת העמדות שלי
            </button>
          )}
          {session.user && (
            <button type="button" className="link min-h-11" onClick={() => {
              if (confirm(`למחוק את החשבון של ${session.user!.email} ואת כל העמדות השמורות בו? אי אפשר לבטל את המחיקה.`)) void run(session.deleteAccount, () => navigate('/'))
            }}>מחיקת החשבון</button>
          )}
        </div>
        {answered === 0 && <p className="mt-3 text-sm text-ink-soft">כדי לראות תוצאות צריך לענות על שאלה אחת לפחות.</p>}
        <p role="status" className="mt-3 empty:hidden">{status}</p>
        {signInAgain && (
          <p role="alert" className="mt-3 font-medium">
            החשבון עוד לא נמחק. אי אפשר לבטל מחיקה, ולכן צריך להיכנס שוב ואז ללחוץ על „מחיקת החשבון” תוך 10 דקות.{' '}
            <a className="link" href={googleLoginUrl} onClick={() => rememberReturn('/views')}>כניסה עם Google</a>
          </p>
        )}
        {error && <p role="alert" className="mt-3 font-medium">{error}</p>}
      </div>
    </form>
  )
}

function Question({ axis, view, onAnswer }: { axis: Axis; view?: Position; onAnswer: (view?: Position) => void }) {
  return (
    <fieldset className="py-7">
      <legend className="float-start w-full text-lg font-semibold leading-snug">{axis.statement}</legend>
      <div className="clear-both grid grid-cols-5 pt-4">
        {ANSWERS.map(({ value, label }, i) => {
          // Stored along the axis, so statements worded for the other pole flip.
          const position = value * axis.statement_sign || 0
          return (
            <label key={value} className="group relative flex min-w-0 cursor-pointer flex-col items-center gap-2 py-1 text-center text-sm leading-tight">
              {i > 0 && <span aria-hidden className="absolute end-1/2 start-[-50%] top-[1.35rem] h-0.5 bg-ink/30" />}
              <input type="radio" name={axis.key} className="peer sr-only" checked={view?.position === position}
                onChange={() => onAnswer({ position, importance: view?.importance ?? 1 })} />
              <span aria-hidden className="relative z-[1] flex h-9 w-9 items-center justify-center rounded-full border-2 border-ink bg-white text-lg font-bold text-transparent group-hover:bg-wash peer-checked:bg-ink peer-checked:text-white peer-focus-visible:outline peer-focus-visible:outline-[3px] peer-focus-visible:outline-offset-2 peer-focus-visible:outline-match">✓</span>
              <span className="peer-checked:font-bold">{label}</span>
            </label>
          )
        })}
      </div>
      {view && (
        <div className="mt-3 flex flex-wrap items-center gap-x-6">
          <label className="flex min-h-11 items-center gap-2.5">
            <input type="checkbox" className="h-5 w-5 accent-ink" checked={view.importance === 2}
              onChange={(e) => onAnswer({ ...view, importance: e.target.checked ? 2 : 1 })} />
            הנושא חשוב לי במיוחד
          </label>
          <button type="button" className="link min-h-11" onClick={() => onAnswer(undefined)}>ניקוי התשובה</button>
        </div>
      )}
    </fieldset>
  )
}

function Skeleton() {
  return (
    <div role="status" data-loading className="mt-8 space-y-10 motion-safe:animate-pulse">
      <span className="sr-only">טוען את השאלון</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="space-y-4">
          <div className="h-6 w-4/5 rounded bg-line" />
          <div className="h-9 rounded bg-wash" />
        </div>
      ))}
    </div>
  )
}
