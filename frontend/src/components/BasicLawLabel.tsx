import { basicLaw } from '../lib/basicLaw'

const NAME = { basic: 'חוק יסוד', amendment: 'תיקון לחוק יסוד' }

/** Nothing for a regular law. */
export function BasicLawLabel({ title }: { title: string }) {
  const kind = basicLaw(title)
  if (!kind) return null
  return (
    <span className="inline-flex items-center gap-1.5 rounded border border-ink bg-gold px-2 py-0.5 text-sm font-bold text-ink">
      <svg viewBox="0 0 16 16" aria-hidden className="h-3.5 w-3.5 fill-current">
        <path d="M8 1 1 5v1.4h14V5zM2.4 7.6h2v4.8h-2zm4.6 0h2v4.8H7zm4.6 0h2v4.8h-2zM1 13.4h14V15H1z" />
      </svg>
      {NAME[kind]}
    </span>
  )
}

/** On the law's own page, with what it means. */
export function AboutBasicLaw({ title }: { title: string }) {
  const kind = basicLaw(title)
  if (!kind) return null
  return (
    <section>
      <BasicLawLabel title={title} />
      <p className="mt-2 max-w-[42rem] text-lg">
        {kind === 'amendment' && 'החוק הזה משנה חוק יסוד. '}חוקי היסוד הם פרקי החוקה של ישראל, ומעמדם גבוה ממעמד של חוק רגיל.
      </p>
    </section>
  )
}
