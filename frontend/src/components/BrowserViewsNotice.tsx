import { useState } from 'react'
import { useSession } from '../lib/session'
import { LoadError } from './Notes'

/** Everything the site has to ask or say about answers that may not belong to whoever is signed in. */
export function BrowserViewsNotice() {
  const session = useSession()
  const [closed, setClosed] = useState(false)
  const remove = session.deleteBrowserViews

  if (session.logoutFailed) {
    return (
      <div className="wrap">
        <LoadError text="היציאה לא הצליחה, והחשבון עדיין פתוח בדפדפן הזה. כדאי לנסות שוב." onRetry={session.logout} byHand />
      </div>
    )
  }
  if (session.accountFailed) {
    return <div className="wrap"><LoadError text="לא הצלחנו לטעון את העמדות השמורות בחשבון, ולכן הן לא מוצגות." onRetry={session.reload} byHand /></div>
  }
  if (session.question === 'ask') {
    return (
      <Band label="תשובות בדפדפן" text="בדפדפן הזה יש תשובות לשאלון. הן שלך?">
        <button className="btn-quiet" onClick={session.claimBrowserViews}>כן</button>
        <button className="btn-quiet" onClick={remove}>לא, למחוק אותן מהדפדפן</button>
      </Band>
    )
  }
  if (session.question === 'differ' && !closed) {
    return (
      <Band label="תשובות בדפדפן" text="מוצגות העמדות השמורות בחשבון. בדפדפן הזה יש גם תשובות אחרות, שלא נשמרו בחשבון.">
        <button className="btn-quiet" onClick={remove}>למחוק אותן מהדפדפן</button>
        <button className="link min-h-11 font-medium" onClick={() => setClosed(true)}>להשאיר אותן</button>
      </Band>
    )
  }
  if (session.leftBehind) {
    return (
      <Band label="תשובות בדפדפן" text="יצאת מהחשבון. התשובות שלא נשמרו בו עדיין נמצאות בדפדפן הזה.">
        <button className="btn-quiet" onClick={remove}>למחוק אותן מהדפדפן</button>
        <button className="link min-h-11 font-medium" onClick={session.dismissLeftBehind}>להשאיר אותן</button>
      </Band>
    )
  }
  return null
}

function Band({ label, text, children }: { label: string; text: string; children: React.ReactNode }) {
  return (
    <section aria-label={label} className="border-b border-line bg-wash">
      <div className="wrap flex flex-wrap items-center gap-x-5 gap-y-2 py-3">
        <p role="status">{text}</p>
        {children}
      </div>
    </section>
  )
}
