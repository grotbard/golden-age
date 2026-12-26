import { Link } from 'react-router-dom'
import { countLaws, formatDate } from '../lib/format'
import { listAddress, toPanels } from '../lib/trends'
import type { MonthBar, PaceData } from '../lib/types'

const PLOT = 128 // px, the height of the tallest bar
const RECESS = 'bg-[repeating-linear-gradient(135deg,theme(colors.line)_0_2px,theme(colors.wash)_2px_7px)]'
const REMARK = { whole: 'כולו בפגרה', part: 'חלקו בפגרה' }

const remarks = (bar: MonthBar) =>
  [bar.recess && REMARK[bar.recess], bar.partial && 'החודש עוד לא הסתיים'].filter(Boolean).join(', ')
const shortMonth = (key: string) => new Date(`${key}-15`).toLocaleDateString('he-IL', { month: 'short', timeZone: 'UTC' })

/** Laws per month. Every row of twelve months has the same scale. */
export function PaceChart({ chart }: { chart: PaceData }) {
  const most = Math.max(...chart.bars.map((b) => b.count))
  return (
    <section aria-labelledby={chart.key}>
      <h2 id={chart.key} className="text-heading">{chart.title}</h2>
      <p className="mt-2 max-w-2xl">
        {chart.definition} מ־{formatDate(chart.period.start)} עד {formatDate(chart.period.end)}. מקור: {chart.source}.
      </p>
      <p className="mt-2 flex max-w-2xl items-start gap-2.5">
        <span aria-hidden className={`mt-1 h-4 w-7 shrink-0 border border-line ${RECESS}`} />
        <span>הפגרה הארוכה, לפי המאגר. פגרת האביב לא מופיעה במאגר, ולכן היא לא מסומנת. גם בפגרה המליאה מתכנסת לפעמים ומעבירה חוקים.</span>
      </p>

      <div className="mt-8 grid gap-x-12 gap-y-10 lg:grid-cols-2">
        {toPanels(chart).map(({ bars, recesses }) => {
          const last = bars[bars.length - 1]
          return (
            <figure key={bars[0].key}>
              <figcaption className="font-semibold">
                הכנסת ה־{last.term}: {bars.length > 1 ? `${bars[0].label} עד ${last.label}` : last.label}
                {last.partial && <span className="font-normal text-ink-soft"> · נתון חלקי, עד {formatDate(chart.period.end)}</span>}
              </figcaption>
              <div className="relative mt-3">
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
          )
        })}
      </div>

      {chart.left_out.count > 0 && (
        <p className="mt-8 max-w-2xl">
          לא נספרו כאן <Link to={listAddress(chart, chart.left_out)} className="link font-medium">{countLaws(chart.left_out.count)}</Link>{' '}
          שאין להם הצבעה סופית במאגר, ולכן החודש שלהם לא ידוע.
        </p>
      )}
      <details className="mt-6 border-y border-line py-2">
        <summary className="min-h-11 cursor-pointer content-center font-semibold">אותם מספרים בטבלה</summary>
        <table className="mb-3 mt-2 w-full max-w-2xl text-start">
          <thead>
            <tr className="border-b border-ink text-start">
              <th scope="col" className="py-2 text-start">חודש</th>
              <th scope="col" className="py-2 text-start">חוקים</th>
              <th scope="col" className="py-2 text-start">הערה</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {chart.bars.map((bar) => (
              <tr key={bar.key}>
                <th scope="row" className="py-1 text-start font-normal">{bar.label}</th>
                <td className="py-1">
                  {bar.count > 0
                    ? <Link to={listAddress(chart, bar)} className="link inline-block min-h-7 min-w-11 content-center font-medium" aria-label={`${bar.label}: ${countLaws(bar.count)}`}>{bar.count}</Link>
                    : 0}
                </td>
                <td className="py-1 text-ink-soft">{remarks(bar)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

function Month({ bar, most, to }: { bar: MonthBar; most: number; to: string }) {
  const remark = remarks(bar)
  const said = `${bar.label}: ${bar.count > 0 ? countLaws(bar.count) : 'אין חוקים'}${remark && ` (${remark})`}`
  const drawn = (
    <>
      <span aria-hidden className="flex flex-col items-center justify-end" style={{ height: PLOT + 28 }}>
        <span className={`rounded-sm bg-white px-1 text-sm leading-5 ${bar.count ? 'font-semibold' : 'mb-1 text-ink-soft'}`}>{bar.count}</span>
        {bar.count > 0 && (
          <span
            className={`mt-0.5 w-3/5 max-w-6 rounded-t ${bar.partial ? 'border-2 border-b-0 border-ink bg-white' : 'bg-ink group-hover:bg-ink-soft'}`}
            style={{ height: Math.max(3, (bar.count / most) * PLOT) }}
          />
        )}
      </span>
      <span aria-hidden className="mt-1 block text-center text-xs leading-5 text-ink-soft">{shortMonth(bar.key)}</span>
    </>
  )
  return (
    <li>
      {bar.count > 0
        ? <Link to={to} aria-label={said} title={said} className="group block">{drawn}</Link>
        : <div title={said}><span className="sr-only">{said}</span>{drawn}</div>}
    </li>
  )
}
