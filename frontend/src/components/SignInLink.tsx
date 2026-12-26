import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { rememberReturn } from '../lib/returnTo'

/** To the sign-in page, and back here afterwards. */
export function SignInLink({ className, children }: { className: string; children: ReactNode }) {
  const { pathname, search } = useLocation()
  return (
    <Link to="/login" className={className} onClick={() => pathname !== '/login' && rememberReturn(pathname + search)}>{children}</Link>
  )
}
