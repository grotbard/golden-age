import type { Bar, Chart, Measure } from './types'

export const measures = (chart: Chart): Measure[] => [...chart.bars, ...chart.lists]

/**
 * The list behind a number, or null when there is none to open. The address
 * says how many laws the number had, so an old link can tell when that changed.
 */
export const listAddress = (chart: Chart, measure: Measure) =>
  measure.laws?.length ? `/trends/${chart.key}/${measure.key}?n=${measure.count}` : null

export type MonthBar = Bar & { month: NonNullable<Bar['month']> }
export interface Panel {
  bars: MonthBar[]
  /** Where each recess falls, as shares of the twelve months. */
  recesses: { from: number; to: number }[]
}

/** Each Knesset's months in rows of twelve, starting with the month it began. */
export function toPanels({ bars, recesses }: Chart): { term: number; panels: Panel[] }[] {
  const months = bars.filter((bar): bar is MonthBar => bar.month !== null)
  return [...new Set(months.map((bar) => bar.month.term))].map((term) => {
    const own = months.filter((bar) => bar.month.term === term)
    /** Months since this Knesset began, with the day as a part of its month. */
    const at = (day: string, after: 0 | 1) => {
      const [year, month, date] = day.split('-').map(Number)
      const [firstYear, firstMonth] = own[0].key.split('-').map(Number)
      return (year - firstYear) * 12 + month - firstMonth + (date - 1 + after) / new Date(Date.UTC(year, month, 0)).getUTCDate()
    }
    const panels: Panel[] = []
    for (let first = 0; first < own.length; first += 12) {
      const shown = own.slice(first, first + 12)
      panels.push({
        bars: shown,
        recesses: recesses
          .map((r) => ({ from: Math.max(0, at(r.start, 0) - first) / 12, to: Math.min(shown.length, at(r.end, 1) - first) / 12 }))
          .filter((r) => r.to > r.from),
      })
    }
    return { term, panels }
  })
}
