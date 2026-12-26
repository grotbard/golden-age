import { Link, NavLink, Outlet } from 'react-router-dom'
import { googleLoginUrl } from '../lib/api'
import { useSession } from '../lib/session'

const nav = ({ isActive }: { isActive: boolean }) =>
  isActive ? 'font-bold underline underline-offset-8' : 'hover:underline underline-offset-8'

export function Layout() {
  const { user, googleEnabled, logout } = useSession()
  return (
    <>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-4">
          <Link to="/" className="font-display text-2xl font-bold text-brand">תור הזהב</Link>
          <nav className="flex gap-5">
            <NavLink to="/" end className={nav}>חוקים</NavLink>
            <NavLink to="/views" className={nav}>העמדות שלי</NavLink>
            <NavLink to="/method" className={nav}>איך זה עובד</NavLink>
          </nav>
          <div className="ms-auto text-sm">
            {user ? (
              <span className="flex items-center gap-3">
                {user.full_name || user.email}
                <button className="underline" onClick={() => void logout()}>יציאה</button>
              </span>
            ) : (
              googleEnabled && <a className="btn-quiet" href={googleLoginUrl}>כניסה עם Google</a>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-8"><Outlet /></main>
    </>
  )
}
