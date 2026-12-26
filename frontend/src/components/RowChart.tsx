import { Link } from 'react-router-dom'
import { countLaws } from '../lib/format'
import { listAddress } from '../lib/trends'
import type { Bar, Chart } from '../lib/types'

/** Longer names go above their bar on small screens. */
const SHORT = 10

/** One bar in a row, with its number at the end. Every row has the same scale. */
export function RowChart({ chart }: { chart: Chart }) {
  const most = Math.max(...chart.bars.map((b) => b.count))
  const short = chart.bars.every((b) => b.label.length <= SHORT)
  return (
    <ol className="max-w-4xl space-y-1">
      {chart.bars.map((bar) => (
        <li key={bar.key}><Row bar={bar} most={most} short={short} to={listAddress(chart, bar)} /></li>
      ))}
    </ol>
  )
}

function Row({ bar, most, short, to }: { bar: Bar; most: number; short: boolean; to: string | null }) {
  const layout = `group grid min-h-8 items-center gap-x-4 rounded-sm py-1 ${short ? 'grid-cols-[5.5rem_minmax(0,1fr)]' : 'sm:grid-cols-[15rem_minmax(0,1fr)]'}`
  const drawn = (
    <>
      <span className={`leading-snug ${to ? 'decoration-ink/40 underline-offset-4 group-hover:underline' : ''}`}>{bar.label}</span>
      <span className="flex items-center gap-2">
        {bar.count > 0 && (
          <span className={`h-5 shrink-0 rounded-e ${bar.highlight ? 'border-2 border-ink bg-gold' : 'bg-ink group-hover:bg-ink-soft'}`}
            style={{ width: `max(3px, calc((100% - 9.5rem) * ${bar.count / most}))` }} />
        )}
        <span className="whitespace-nowrap">
          <span className="font-semibold">{bar.count.toLocaleString('he-IL')}</span>
          {bar.remark && <span className="text-sm text-ink-soft"> · {bar.remark}</span>}
        </span>
      </span>
    </>
  )
  if (!to) return <div className={layout}>{drawn}</div>
  const said = `${bar.label}: ${countLaws(bar.count)}${bar.remark ? `, ${bar.remark}` : ''}`
  return <Link to={to} aria-label={said} className={layout}>{drawn}</Link>
}
