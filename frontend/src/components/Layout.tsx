import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { useSession } from '../lib/session'
import { historyEntry, useScroll } from '../lib/useScroll'
import { BrowserViewsNotice } from './BrowserViewsNotice'
import { Checked } from './Checked'
import { CatchCrash } from './ErrorPage'
import { NOT_REVIEWED } from './Notes'
import { SignInLink } from './SignInLink'

/** One square, two opposite halves: the same law from two sides. */
export function Mark({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="3" className="fill-gold" />
      <path d="M16 6a10 10 0 0 1 0 20z" className="fill-ink" />
      <path d="M16 6a10 10 0 0 0 0 20z" className="fill-white" />
    </svg>
  )
}

const nav = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center border-b-[3px] pt-[3px] ${isActive ? 'border-gold font-semibold' : 'border-transparent hover:border-line'}`

export function Layout() {
  const { user, loading, googleEnabled, logout, epoch } = useSession()
  const place = historyEntry(useLocation())
  useScroll()
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="btn-primary absolute start-4 top-2 z-10 -translate-y-20 focus:translate-y-0">דילוג לתוכן</a>
      <header className="border-b border-line">
        <div className="wrap flex flex-wrap items-center gap-x-8 pt-3 sm:pt-0">
          <Link to="/" className="flex items-center gap-2.5 text-xl font-bold sm:py-4">
            <Mark className="h-8 w-8" />תור הזהב
          </Link>
          <nav aria-label="ראשי" className="order-last flex w-full flex-wrap gap-x-4 sm:order-none sm:gap-6 sm:w-auto">
            <NavLink to="/laws" className={nav}>כל החוקים</NavLink>
            <NavLink to="/legislators" className={nav}>חברי הכנסת</NavLink>
            <NavLink to="/trends" className={nav}>תמונת מצב</NavLink>
            <NavLink to="/views" className={nav}>העמדות שלי</NavLink>
            {/* The footer has it on every screen. */}
            <NavLink to="/method" className={(state) => `${nav(state)} max-sm:hidden`}>איך זה עובד</NavLink>
          </nav>
          <div className="ms-auto text-sm">
            {user ? (
              <span className="flex items-center gap-3">
                <Link to="/account" className="link max-w-32 content-center truncate min-h-11" title="החשבון שלי">{user.full_name || user.email || 'החשבון שלי'}</Link>
                <button className="link min-h-11" onClick={() => void logout()}>יציאה</button>
              </span>
            ) : loading ? (
              // Its place, until we know who is here.
              <span aria-hidden className="btn-quiet invisible">הצטרפות או כניסה</span>
            ) : googleEnabled !== false && (
              // Not offered where the server has no sign-in.
              <SignInLink className="btn-quiet">הצטרפות או כניסה</SignInLink>
            )}
          </div>
        </div>
      </header>

      <BrowserViewsNotice key={`${user?.id}-${epoch}`} />
      <main id="main" tabIndex={-1} className="flex-1 outline-none"><CatchCrash place={place}><Outlet /></CatchCrash></main>

      <footer className="mt-20 bg-ink text-white">
        <div className="wrap grid gap-8 py-12 sm:grid-cols-3">
          <section>
            <h2 className="font-semibold text-gold">המקור</h2>
            <p className="mt-2 text-white/85">
              החוקים, התקצירים הרשמיים והמסמכים מגיעים מהמאגר הפתוח של הכנסת. האתר עצמאי ואינו אתר רשמי של הכנסת.
            </p>
          </section>
          <section>
            <h2 className="font-semibold text-gold">השיטה</h2>
            <p className="mt-2 text-white/85">בינה מלאכותית מסמנת מה כל חוק משנה, עם ציטוט. נוסחה גלויה משווה את זה לעמדות. {NOT_REVIEWED}</p>
            <Link to="/method" className="mt-2 inline-block underline underline-offset-4">איך זה עובד</Link>
          </section>
          <section>
            <h2 className="font-semibold text-gold">הפרטיות</h2>
            <p className="mt-2 text-white/85">
              ההשוואה לעמדות שלך נעשית בדפדפן. העמדות נשמרות בחשבון רק אם ביקשת, ואפשר למחוק אותן בכל רגע.
            </p>
            <Link to="/views" className="mt-2 inline-block underline underline-offset-4">העמדות שלי</Link>
          </section>
        </div>
        <div className="wrap pb-6 text-sm text-white/85">
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-2 border-t border-white/20 pt-5">
            <p className="flex items-center gap-2"><Mark className="h-5 w-5" />תור הזהב</p>
            <Checked />
          </div>
        </div>
      </footer>
    </div>
  )
}
