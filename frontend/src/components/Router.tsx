import type { ReactNode } from 'react'
import { BrowserRouter } from 'react-router'

/** The search boxes keep their text in the address. As a transition, which is the router's
 * default, the address changes too late, and fast typing loses letters. */
export const Router = ({ children }: { children: ReactNode }) => <BrowserRouter useTransitions={false}>{children}</BrowserRouter>
