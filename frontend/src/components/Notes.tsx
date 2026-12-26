import { useEffect, useState } from 'react'
import { Link } from 'react-router'

export const NOT_REVIEWED = 'הניתוח נעשה בבינה מלאכותית ועוד לא נבדק בידי גורם בלתי תלוי.'

/** Belongs next to every result that comes from the analysis. */
export function NotReviewed() {
  return <p className="text-sm text-ink-soft">{NOT_REVIEWED} <HowItWorks /></p>
}

/** Part of every sentence about a result of AI: on small screens the menu doesn't have it. */
export const HowItWorks = () => <Link to="/method" className="underline underline-offset-4">איך זה עובד</Link>

/** `byHand`: for what isn't asked for again by itself, as every query is (lib/retry). */
export function LoadError({ text, onRetry, byHand }: { text: string; onRetry: () => Promise<unknown>; byHand?: boolean }) {
  const [busy, setBusy] = useState(false)
  return (
    <div role="alert" className="mt-6 rounded bg-wash p-5">
      <p>{text}</p>
      {!byHand && <p className="mt-1">ייתכן שהאתר מתעורר אחרי זמן בלי מבקרים. ננסה שוב מעצמנו בעוד כמה שניות.</p>}
      <button className="btn-quiet mt-3" disabled={busy} onClick={() => {
        setBusy(true)
        void onRetry().finally(() => setBusy(false))
      }}>ניסיון נוסף</button>
    </div>
  )
}

const SLOW_MS = 6000

export function ListSkeleton({ text = 'טוען…' }: { text?: string }) {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div data-loading className="mt-8 border-t-2 border-line pt-6">
      <p role="status" className="font-medium">{text}{slow && ' זה לוקח יותר מהרגיל. ייתכן שהאתר מתעורר אחרי זמן בלי מבקרים, וזה יכול לקחת עד דקה.'}</p>
      <div aria-hidden className="mt-6 space-y-10 motion-safe:animate-pulse">
        {[0, 1, 2].map((i) => (
          <div key={i} className="space-y-3 md:ms-44">
            <div className="h-6 w-3/5 rounded bg-line" />
            <div className="h-4 rounded bg-wash" />
            <div className="h-4 w-4/5 rounded bg-wash" />
          </div>
        ))}
      </div>
    </div>
  )
}

export const LOADING_LAWS = 'טוען את החוקים…'
/** Not a filter that found nothing: the site itself has none. */
export const NoLawsYet = () => <p role="status" className="mt-8 border-t-2 border-ink pt-6 text-lg">החוקים עוד לא נטענו לאתר.</p>
