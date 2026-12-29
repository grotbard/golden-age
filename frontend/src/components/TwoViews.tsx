import type { ReactNode } from 'react'
import { DIRECTIONS } from '../lib/labels'
import type { Axis, LawDetail, TagDetail } from '../lib/types'
import { isDescribedAsPassed } from '../lib/validity'
import { computeVerdict, type VerdictKind } from '../lib/verdict'

/** The tag that moves policy most; the first one when several are equal. */
export function mainTag(tags: TagDetail[]): TagDetail | undefined {
  return tags.reduce<TagDetail | undefined>(
    (best, tag) => (best && Math.abs(best.direction) >= Math.abs(tag.direction) ? best : tag),
    undefined,
  )
}

const STYLE: Partial<Record<VerdictKind, { text: string; icon: string; className: string }>> = {
  positive: { text: 'מתקרב לעמדתם', icon: '▲', className: 'bg-ink text-white' },
  negative: { text: 'מתרחק מעמדתם', icon: '▼', className: 'bg-white text-ink' },
}

/**
 * One law seen from the two ends of its main topic, with the line of the
 * official summary behind it. The two views are fixed examples: this must
 * never show, or depend on, the visitor's own.
 */
export function TwoViews({ law, axis, evidence = true, children }: {
  law: LawDetail
  axis: Axis
  evidence?: boolean
  /** A note at the bottom of the card. */
  children?: ReactNode
}) {
  const tag = mainTag(law.tags)
  if (!tag || tag.axis !== axis.key) return null
  const sides = [
    { pole: axis.positive_pole, position: 2 },
    { pole: axis.negative_pole, position: -2 },
  ].map((side) => ({
    ...side,
    verdict: computeVerdict(law, { [axis.key]: { position: side.position, importance: 1 } }),
  }))
  // In a right-to-left page the first is on the right: the side we call right is drawn there.
  const towardFirst = tag.direction > 0
  const length = Math.abs(tag.direction) === 2 ? '44%' : '24%'

  return (
    <figure className="overflow-hidden rounded border border-ink bg-white text-ink">
      <figcaption className="px-5 pt-5 font-semibold">
        {axis.name}: {isDescribedAsPassed(law) ? 'לאן החוק הזיז את המצב כשהתקבל' : 'לאן החוק מזיז את המצב'}
      </figcaption>

      <div className="relative mx-5 mt-6 h-8" aria-hidden>
        <div className="absolute inset-x-0 top-1/2 h-0.5 -translate-y-1/2 bg-ink/25" />
        <div className="absolute right-0 top-1/2 h-4 w-0.5 -translate-y-1/2 bg-ink/40" />
        <div className="absolute left-0 top-1/2 h-4 w-0.5 -translate-y-1/2 bg-ink/40" />
        <div
          className={`absolute top-1/2 flex h-6 -translate-y-1/2 items-center ${towardFirst ? 'left-1/2' : 'right-1/2 flex-row-reverse'}`}
          style={{ width: length, direction: 'ltr' }}
        >
          <div className="h-2 flex-1 bg-ink" />
          <div
            className="h-6 w-5 bg-ink"
            style={{ clipPath: towardFirst ? 'polygon(0 0, 100% 50%, 0 100%)' : 'polygon(100% 0, 0 50%, 100% 100%)' }}
          />
        </div>
        <div className="absolute left-1/2 top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-4 border-ink bg-gold" />
      </div>
      <p className="sr-only">
        {DIRECTIONS[tag.axis][towardFirst ? 1 : 0].name}, {Math.abs(tag.direction) === 2 ? 'באופן ברור' : 'במידה מוגבלת'}
      </p>

      <div className="mt-2 grid grid-cols-2 gap-px bg-line">
        {sides.map(({ pole, verdict }) => {
          const style = STYLE[verdict.kind]
          return (
            <div key={pole} className="flex flex-col bg-white">
              <p className="flex-1 px-4 py-3 sm:px-5">
                <span className="block text-sm text-ink-soft">מי שתומכים ב:</span>
                <span className="font-semibold leading-snug">{pole}</span>
              </p>
              {style && (
                <p className={`ground !border-2 !border-ink flex min-h-14 items-center gap-2 px-4 py-3 font-semibold leading-tight sm:px-5 sm:text-lg ${style.className}`}>
                  <span aria-hidden>{style.icon}</span>{style.text}
                </p>
              )}
            </div>
          )
        })}
      </div>

      {evidence && <div className="px-5 py-5">
        <p>{tag.explanation}</p>
        <blockquote className="mt-3 border-s-4 border-gold ps-4 font-law text-lg leading-relaxed">„{tag.quote}”</blockquote>
        <p className="mt-1 ps-5 text-sm text-ink-soft">מתוך התקציר הרשמי של הכנסת</p>
      </div>}
      {children && <div className="border-t border-line px-5 py-3">{children}</div>}
    </figure>
  )
}
