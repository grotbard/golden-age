import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { googleLoginUrl } from '../lib/api'
import { useAxes } from '../lib/queries'
import { useSession } from '../lib/session'
import type { Axis, Positions } from '../lib/types'

const ANSWERS = [
  { value: 2, label: 'מסכים מאוד' },
  { value: 1, label: 'די מסכים' },
  { value: 0, label: 'באמצע' },
  { value: -1, label: 'די לא מסכים' },
  { value: -2, label: 'מאוד לא מסכים' },
]

export function ViewsPage() {
  const { loading } = useSession()
  const axes = useAxes()
  if (axes.isError) return <p role="alert">לא הצלחנו לטעון את השאלון. כדאי לרענן את הדף.</p>
  if (loading || !axes.data) return <p>טוען…</p>
  return <Questionnaire axes={axes.data} />
}

function Questionnaire({ axes }: { axes: Axis[] }) {
  const session = useSession()
  const navigate = useNavigate()
  const [draft, setDraft] = useState<Positions>(session.positions ?? {})
  const [consent, setConsent] = useState(session.savedToAccount)
  const [error, setError] = useState('')

  async function run(action: () => Promise<void>, then?: () => void) {
    setError('')
    try {
      await action()
      then?.()
    } catch {
      setError('הפעולה לא הושלמה. כדאי לנסות שוב.')
    }
  }

  return (
    <form onSubmit={(e) => {
      e.preventDefault()
      void run(() => session.savePositions(draft, Boolean(session.user) && consent), () => navigate('/'))
    }}>
      <h1 className="text-3xl font-bold">העמדות שלי</h1>
      <p className="mt-2 text-ink/75">אפשר לדלג על כל שאלה. נושא שדילגת עליו לא ישפיע על התוצאות.</p>
      {!session.user && session.googleEnabled && (
        <p className="mt-2">כבר שמרת עמדות בחשבון? <a className="underline" href={googleLoginUrl}>כניסה עם Google</a></p>
      )}

      <div className="mt-6 space-y-4">
        {axes.map((axis) => {
          const view = draft[axis.key]
          return (
            <fieldset key={axis.key} className="card">
              <legend className="float-start w-full text-lg font-medium">{axis.statement}</legend>
              <div className="clear-both flex flex-wrap gap-2 pt-3">
                {ANSWERS.map(({ value, label }) => {
                  // Stored along the axis, so statements worded for the other pole flip.
                  const position = value * axis.statement_sign
                  return (
                    <label key={value} className="cursor-pointer rounded-lg border border-line px-3 py-2 has-[:checked]:border-ink has-[:checked]:bg-ink has-[:checked]:text-white has-[:focus-visible]:outline has-[:focus-visible]:outline-2">
                      <input type="radio" className="sr-only" name={axis.key}
                        checked={view !== undefined && view.position === position}
                        onChange={() => setDraft({ ...draft, [axis.key]: { position: position || 0, importance: view?.importance ?? 1 } })} />
                      {label}
                    </label>
                  )
                })}
              </div>
              {view && (
                <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={view.importance === 2}
                      onChange={(e) => setDraft({ ...draft, [axis.key]: { ...view, importance: e.target.checked ? 2 : 1 } })} />
                    הנושא חשוב לי במיוחד
                  </label>
                  <button type="button" className="underline" onClick={() => {
                    const { [axis.key]: _, ...rest } = draft
                    setDraft(rest)
                  }}>ניקוי התשובה</button>
                </div>
              )}
            </fieldset>
          )
        })}
      </div>

      <div className="card mt-6">
        {session.user ? (
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1.5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>אני מסכים/ה שהעמדות הפוליטיות שלי יישמרו בחשבון. בלי הסכמה הן יישמרו רק בדפדפן הזה.</span>
          </label>
        ) : (
          <p>התשובות נשמרות רק בדפדפן הזה ולא נשלחות אלינו.</p>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button className="btn-primary" disabled={Object.keys(draft).length === 0}>שמירה והצגת התוצאות</button>
          {session.positions && (
            <button type="button" className="btn-quiet" onClick={() => void run(session.clearPositions, () => setDraft({}))}>
              מחיקת העמדות שלי
            </button>
          )}
          {session.user && (
            <button type="button" className="text-sm text-clash underline" onClick={() => {
              if (confirm('למחוק את החשבון ואת כל העמדות השמורות בו?')) void run(session.deleteAccount, () => navigate('/'))
            }}>מחיקת החשבון</button>
          )}
        </div>
        {error && <p role="alert" className="mt-3 text-clash">{error}</p>}
      </div>
    </form>
  )
}
