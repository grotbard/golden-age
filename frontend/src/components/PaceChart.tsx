import { Link } from 'react-router-dom'
import { countLaws } from '../lib/format'
import { listAddress, toPanels, type MonthBar } from '../lib/trends'
import type { Chart } from '../lib/types'

const PLOT = 128 // px, the height of the tallest bar
const RECESS = 'bg-[repeating-linear-gradient(135deg,theme(colors.line)_0_2px,theme(colors.wash)_2px_7px)]'
const IN_RECESS = { whole: 'כולו בפגרה', part: 'חלקו בפגרה' }

export const remarks = ({ recess, partial }: MonthBar['month']) =>
  [recess && IN_RECESS[recess], partial && 'החודש עוד לא הסתיים'].filter(Boolean).join(', ')
const month = (key: string, options: Intl.DateTimeFormatOptions) =>
  new Date(`${key}-15`).toLocaleDateString('he-IL', { ...options, timeZone: 'UTC' })
const shortDate = (key: string) => month(key, { month: 'short', year: 'numeric' })

/** Laws per month, in rows of twelve months on one scale. */
export function PaceChart({ chart }: { chart: Chart }) {
  const most = Math.max(...chart.bars.map((b) => b.count))
  return (
    <>
      <p className="flex flex-wrap items-center gap-x-6 gap-y-1">
        <span>אותו קנה מידה בכל השנים.</span>
        <span className="flex items-center gap-2"><span aria-hidden className={`h-4 w-7 border border-line ${RECESS}`} />הפגרה הארוכה</span>
      </p>
      {toPanels(chart).map(({ term, panels }) => (
        <div key={term} className="mt-6">
          <h3 className="text-lg font-semibold">הכנסת ה־{term}</h3>
          <div className="mt-4 grid gap-x-12 gap-y-9 lg:grid-cols-2">
            {panels.map(({ bars, recesses }) => (
              <figure key={bars[0].key}>
                <figcaption className="font-medium">
                  {shortDate(bars[0].key)}{bars.length > 1 && ` – ${shortDate(bars[bars.length - 1].key)}`}
                </figcaption>
                <div className="relative mt-2">
                  <div aria-hidden className="absolute start-0 top-0 w-full" style={{ height: PLOT + 28 }}>
                    {recesses.map((r) => (
                      <div key={r.from} className={`absolute inset-y-0 pt-1.5 text-center text-sm leading-5 ${RECESS}`}
                        style={{ insetInlineStart: `${r.from * 100}%`, width: `${(r.to - r.from) * 100}%` }}>
                        {/* Written only where it fits: from about two months. */}
                        {r.to - r.from > 0.15 && <span className="rounded-sm bg-white px-1">פגרה</span>}
                      </div>
                    ))}
                    <div className="absolute bottom-0 start-0 border-b border-ink" style={{ width: `${(bars.length / 12) * 100}%` }} />
                  </div>
                  <ol className="relative grid grid-cols-12">
                    {bars.map((bar) => <Month key={bar.key} bar={bar} most={most} to={listAddress(chart, bar)} />)}
                  </ol>
                </div>
              </figure>
            ))}
          </div>
        </div>
      ))}
    </>
  )
}

function Month({ bar, most, to }: { bar: MonthBar; most: number; to: string | null }) {
  const remark = remarks(bar.month)
  const said = `${bar.label}: ${to ? countLaws(bar.count) : 'אין חוקים'}${remark && ` (${remark})`}`
  const fill = bar.highlight ? 'border-2 border-ink bg-gold' : bar.month.partial ? 'border-2 border-b-0 border-ink bg-white' : 'bg-ink group-hover:bg-ink-soft'
  const drawn = (
    <>
      <span aria-hidden className="flex flex-col items-center justify-end" style={{ height: PLOT + 28 }}>
        <span className={`rounded-sm bg-white px-1 text-sm leading-5 ${to ? 'font-semibold' : 'mb-1 text-ink-soft'}`}>{bar.count}</span>
        {to && <span className={`mt-0.5 w-3/5 max-w-6 rounded-t ${fill}`} style={{ height: Math.max(3, (bar.count / most) * PLOT) }} />}
      </span>
      <span aria-hidden className="mt-1 block text-center text-xs leading-5 text-ink-soft">{month(bar.key, { month: 'short' })}</span>
    </>
  )
  return (
    <li>
      {to
        ? <Link to={to} aria-label={said} title={said} className="group block">{drawn}</Link>
        : <div title={said}><span className="sr-only">{said}</span>{drawn}</div>}
    </li>
  )
}
