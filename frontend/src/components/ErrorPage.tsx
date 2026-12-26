import { Component, useEffect, type ReactNode } from 'react'
import { useTitle } from '../lib/useTitle'

interface Props {
  /** Another value means the visitor moved on, so the page gets a new chance. */
  place?: string
  /** Without the router, which is what crashed, the back button changes only the address. */
  whole?: boolean
  children: ReactNode
}

/** Shows a message instead of a page that crashed. Without it, React removes everything. */
export class CatchCrash extends Component<Props, { crashed: boolean; place?: string }> {
  state = { crashed: false, place: this.props.place }

  static getDerivedStateFromError = () => ({ crashed: true })
  static getDerivedStateFromProps = ({ place }: Props, state: { place?: string }) =>
    place === state.place ? null : { crashed: false, place }

  render() {
    return this.state.crashed ? <ErrorPage whole={this.props.whole} /> : this.props.children
  }
}

/** Uses nothing that may be what crashed: no router, no session, no data. */
function ErrorPage({ whole }: { whole?: boolean }) {
  useTitle('משהו השתבש')
  useEffect(() => {
    if (!whole) return
    const reload = () => window.location.reload()
    window.addEventListener('popstate', reload)
    return () => window.removeEventListener('popstate', reload)
  }, [whole])
  return (
    <div role="alert" className="wrap py-20">
      <h1 className="text-title">משהו השתבש</h1>
      <p className="mt-3 max-w-2xl text-lg">יש תקלה אצלנו, והדף הזה לא נפתח. אפשר לטעון אותו מחדש או לעבור לדף אחר.</p>
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
        <button className="btn-primary" onClick={() => window.location.reload()}>טעינה מחדש</button>
        <a href="/laws" className="link min-h-11 content-center font-medium">לכל החוקים</a>
      </div>
    </div>
  )
}
