import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { Consent, useConsentText } from '../components/Consent'
import { LoadError } from '../components/Notes'
import { SignInLink } from '../components/SignInLink'
import { ApiError } from '../lib/api'
import { goesWithout } from '../lib/browserViews'
import { useAxes } from '../lib/queries'
import { rememberReturn } from '../lib/returnTo'
import { useSession } from '../lib/session'
import type { Axis, Position, Positions, Profile } from '../lib/types'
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
  const { loading, user, positions, googleEnabled, question, accountFailed, epoch } = useSession()
  const axes = useAxes()
  // Decided once, on the way in: deleting the answers here mustn't lead away.
  const [offered, setOffered] = useState<boolean | null>(null)
  if (!loading && offered === null) setOffered(Boolean(googleEnabled) && !user && !positions && !goesWithout())
  if (offered) return <Offer />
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

/** Whoever has neither an account nor answers is first asked how to go on. */
function Offer() {
  useState(() => rememberReturn('/views'))
  return <Navigate to="/login" replace />
}

/** What someone chose, in the words of the questionnaire. */
export function answerLabel(axis: Axis, view: Position | undefined) {
  if (!view) return 'בלי תשובה'
  const label = ANSWERS.find((a) => (a.value * axis.statement_sign || 0) === view.position)?.label ?? ''
  return view.importance === 2 ? `${label}, חשוב במיוחד` : label
}

function Questionnaire({ axes }: { axes: Axis[] }) {
  const session = useSession()
  const { user, kept } = session
  const navigate = useNavigate()
  const storing = Boolean(user && session.config?.storing)
  const [draft, setDraft] = useState<Positions>(session.positions ?? {})
  /** The answers in the account that a save replaces. */
  const [replaces, setReplaces] = useState(kept)
  // Whoever agreed to the present text isn't asked again.
  const [agreed, setAgreed] = useState(session.savedToAccount && !kept?.ask_again)
  const [ticked, setTicked] = useState(false)
  const consent = useConsentText(storing)
  /** Another device saved others meanwhile. */
  const [newer, setNewer] = useState<Profile | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const answered = axes.filter((a) => draft[a.key]).length
  const toAccount = storing && (agreed || ticked)
  // Saving in the browser alone would delete what the account holds, and it couldn't be put back.
  const stuck = Boolean(user && kept && !storing)

  async function run(action: () => Promise<void>, then?: () => void) {
    setError('')
    setStatus('')
    try {
      await action()
      then?.()
    } catch {
      setError('הפעולה לא הושלמה. כדאי לנסות שוב.')
    }
  }

  async function save(over: Profile | null) {
    // The text that they agreed to, not the one that holds now: the server refuses if it changed.
    const version = agreed ? over?.consent_version : consent.text?.version
    if (toAccount && !version) throw new Error('No text to agree to')
    try {
      await session.savePositions(draft, toAccount ? version! : null, over)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      if (err.status === 401) await session.reload()
      if (err.code === 'consent_changed') {
        await consent.load()
        setAgreed(false)
        setTicked(false)
        setError('פרטי השמירה השתנו, והתשובות עוד לא נשמרו. צריך לקרוא ולאשר שוב.')
        return
      }
      if (err.code !== 'other_answers') throw err
      // Asked only now, so whoever isn't signed in any more never sees them.
      const now = await session.accountNow()
      setReplaces(now)
      if (now) {
        setNewer(now)
        return
      }
      // Deleted from another device, and the consent with them.
      setAgreed(false)
      setTicked(false)
      setError('התשובות נמחקו מהחשבון ממכשיר אחר. כדי לשמור בו שוב, צריך לאשר שוב.')
      return
    }
    navigate('/')
  }
  function answer(axis: string, view: Position | undefined) {
    const { [axis]: _, ...rest } = draft
    setDraft(view ? { ...rest, [axis]: view } : rest)
  }

  return (
    <form onSubmit={(e) => {
      e.preventDefault()
      if (!toAccount && session.question === 'differ' && !confirm('בדפדפן הזה יש תשובות אחרות. השמירה תחליף אותן. להמשיך?')) return
      if (!toAccount && replaces && !confirm('בלי האישור, התשובות יימחקו מהחשבון ויישמרו רק בדפדפן הזה. להמשיך?')) return
      void run(() => save(replaces))
    }}>
      {!user && session.googleEnabled && (
        <p className="mt-2 text-sm text-ink-soft">בלי חשבון, התשובות נשמרות רק בדפדפן הזה. <SignInLink className="link">אפשר לשמור אותן גם בחשבון</SignInLink></p>
      )}
      {kept && !kept.positions && (
        <p role="alert" className="mt-4 rounded bg-wash p-4 font-medium">את התשובות ששמרת בחשבון אי אפשר לקרוא יותר, גם לא אצלנו. אפשר לענות שוב.</p>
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
        {!user ? <p>התשובות נשמרות רק בדפדפן הזה ולא נשלחות אלינו.</p>
          : stuck ? <p className="font-medium">כרגע אי אפשר לשמור שינויים בחשבון. התשובות שכבר שמורות בו נשארו כמו שהן.</p>
          : !storing ? <p>כרגע אי אפשר לשמור תשובות בחשבון. הן יישמרו רק בדפדפן הזה ולא יישלחו אלינו.</p>
          : agreed ? <p>התשובות נשמרות בחשבון, מוצפנות, לפי ההסכמה שנתת. <Link to="/account" className="link">לביטול ההסכמה</Link></p>
          : consent.text === null ? <LoadError text="לא הצלחנו לטעון את פרטי השמירה בחשבון. אפשר לשמור רק בדפדפן הזה." onRetry={consent.load} byHand />
          : consent.text && (
            <>
              <Consent text={consent.text} checked={ticked} onChange={setTicked} changed={Boolean(kept?.positions && kept.ask_again)} />
              <p className="mt-3">בלי האישור, התשובות נשמרות רק בדפדפן הזה.</p>
            </>
          )}
        {newer ? <Which axes={axes} here={draft} there={newer.positions}
          onHere={() => void run(async () => { setNewer(null); await save(newer) })} onThere={() => void run(session.reload)} /> : (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button className="btn-primary" disabled={answered === 0 || stuck}>שמירה והצגת התוצאות</button>
            {(session.positions || kept) && (
              <button type="button" className="btn-quiet" onClick={() => void run(session.clearPositions, () => {
                setDraft({})
                setAgreed(false)
                setTicked(false)
                setReplaces(null)
                setStatus('העמדות נמחקו.')
              })}>
                מחיקת העמדות שלי
              </button>
            )}
          </div>
        )}
        {answered === 0 && <p className="mt-3 text-sm text-ink-soft">כדי לראות תוצאות צריך לענות על שאלה אחת לפחות.</p>}
        <p role="status" className="mt-3 empty:hidden">{status}</p>
        {error && <p role="alert" className="mt-3 font-medium">{error}</p>}
      </div>
    </form>
  )
}

/** The account got other answers from another device. Nothing is merged, and nothing is replaced unasked. */
function Which({ axes, here, there, onHere, onThere }: {
  axes: Axis[]; here: Positions; there: Positions | null; onHere: () => void; onThere: () => void
}) {
  const differ = axes.filter((a) => answerLabel(a, here[a.key]) !== answerLabel(a, there?.[a.key]))
  return (
    <div role="alert" className="mt-5 border-t border-line pt-5">
      <p className="font-semibold">בחשבון נשמרו בינתיים תשובות אחרות, ממכשיר אחר. אילו לשמור?</p>
      <ul className="mt-3 space-y-2">
        {differ.map((a) => (
          <li key={a.key}>
            <span className="font-medium">{a.name}</span>
            <span className="block text-sm">כאן: {answerLabel(a, here[a.key])}</span>
            <span className="block text-sm">בחשבון: {there ? answerLabel(a, there[a.key]) : 'אי אפשר לקרוא'}</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap gap-3">
        <button type="button" className="btn-primary" onClick={onHere}>את אלה שכאן</button>
        <button type="button" className="btn-quiet" onClick={onThere}>את אלה שבחשבון</button>
      </div>
    </div>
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
