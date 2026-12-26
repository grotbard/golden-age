import type { Measure, MonthBar, PaceData } from './types'

/** The address says how many laws the number had, so an old link can tell when that changed. */
export const listAddress = (chart: PaceData, measure: Measure) => `/trends/${chart.key}/${measure.key}?n=${measure.count}`

export const measures = (chart: PaceData): Measure[] => [...chart.bars, chart.left_out]

export interface Panel {
  bars: MonthBar[]
  /** Where each recess falls, as shares of the twelve months. */
  recesses: { from: number; to: number }[]
}

/** The months in rows of twelve, starting when the first Knesset shown began its work. */
export function toPanels({ bars, recesses }: PaceData): Panel[] {
  const place = new Map(bars.map((bar, i) => [bar.key, i]))
  /** Months since the first bar, with the day as a part of its month. */
  const at = (day: string, after: 0 | 1) => {
    const [year, month, date] = day.split('-').map(Number)
    return (place.get(day.slice(0, 7)) ?? 0) + (date - 1 + after) / new Date(Date.UTC(year, month, 0)).getUTCDate()
  }
  const panels: Panel[] = []
  for (let first = 0; first < bars.length; first += 12) {
    const inside = recesses
      .map((r) => ({ from: Math.max(0, at(r.start, 0) - first) / 12, to: Math.min(12, at(r.end, 1) - first) / 12 }))
      .filter((r) => r.to > r.from)
    panels.push({ bars: bars.slice(first, first + 12), recesses: inside })
  }
  return panels
}
