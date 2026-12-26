import { useState } from 'react'
import { Link } from 'react-router-dom'

export const NOT_REVIEWED = 'הניתוח נעשה בבינה מלאכותית ועוד לא נבדק בידי גורם בלתי תלוי.'

/** Belongs next to every result that comes from the analysis. */
export function NotReviewed() {
  return <p className="text-sm text-ink-soft">{NOT_REVIEWED} <HowItWorks /></p>
}

/** Part of every sentence about a result of AI: on small screens the menu doesn't have it. */
export const HowItWorks = () => <Link to="/method" className="underline underline-offset-4">איך זה עובד</Link>

export function LoadError({ text, onRetry }: { text: string; onRetry: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false)
  return (
    <div role="alert" className="mt-6 rounded bg-wash p-5">
      <p>{text}</p>
      <button className="btn-quiet mt-3" disabled={busy} onClick={() => {
        setBusy(true)
        void onRetry().finally(() => setBusy(false))
      }}>ניסיון נוסף</button>
    </div>
  )
}

export function ListSkeleton() {
  return (
    <div role="status" data-loading className="mt-8 space-y-10 border-t-2 border-line pt-6 motion-safe:animate-pulse">
      <span className="sr-only">טוען חוקים</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="space-y-3 md:ms-44">
          <div className="h-6 w-3/5 rounded bg-line" />
          <div className="h-4 rounded bg-wash" />
          <div className="h-4 w-4/5 rounded bg-wash" />
        </div>
      ))}
    </div>
  )
}
