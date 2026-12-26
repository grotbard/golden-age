import { Fragment } from 'react'
import { Link } from 'react-router-dom'
import { countLaws } from '../lib/format'
import { listAddress, measures } from '../lib/trends'
import type { Bar, Chart, Sentence } from '../lib/types'
import { WHY_NOT_RECORDED } from '../lib/votes'
import { HowItWorks } from './Notes'
import { PaceChart, remarks } from './PaceChart'
import { RowChart } from './RowChart'

/** One chart: what it shows and when above it, the limits of the data and a table below. */
export function ChartFrame({ chart }: { chart: Chart }) {
  const query = chart.bars.find((bar) => bar.source_url)?.source_url
  return (
    <section aria-labelledby={chart.key} className="border-t-2 border-ink py-10">
      <h2 id={chart.key} className="max-w-3xl text-heading">{chart.title}</h2>
      <p className="mt-2 max-w-2xl">
        <Said sentence={chart.definition} chart={chart} />{' '}
        <span className="text-ink-soft">{chart.period}</span>
      </p>

      {chart.bars.length > 0 && (
        <div className="mt-7">{chart.bars[0].month ? <PaceChart chart={chart} /> : <RowChart chart={chart} />}</div>
      )}

      <div className="mt-6 max-w-2xl space-y-1.5 text-ink-soft">
        {chart.by_ai && <p>{chart.by_ai} <HowItWorks /></p>}
        {chart.key === 'decided' && <p>{WHY_NOT_RECORDED}</p>}
        {chart.notes.map((note, i) => <p key={i}><Said sentence={note} chart={chart} /></p>)}
        <p>
          מקור: המאגר הפתוח של הכנסת.
          {query && <> <a href={query} target="_blank" rel="noreferrer" className="link">השאילתה שסופרת את ההצעות שהוגשו</a></>}
        </p>
      </div>
      {chart.bars.length > 0 && <Table chart={chart} />}
    </section>
  )
}

function Said({ sentence, chart }: { sentence: Sentence; chart: Chart }) {
  return sentence.map((part, i) => {
    if (typeof part === 'string') return <Fragment key={i}>{part}</Fragment>
    const measure = measures(chart).find((m) => m.key === part.list)
    const address = measure && listAddress(chart, measure)
    return address ? <Link key={i} to={address} className="link font-medium">{part.text}</Link> : <Fragment key={i}>{part.text}</Fragment>
  })
}

const remark = (bar: Bar) => bar.remark ?? (bar.month ? remarks(bar.month) : '')

function Table({ chart }: { chart: Chart }) {
  const remarked = chart.bars.some(remark)
  return (
    <details className="mt-5 border-y border-line py-2">
      <summary className="min-h-11 cursor-pointer content-center font-semibold">אותם מספרים בטבלה</summary>
      <table className="mb-3 mt-2 w-full max-w-2xl">
        <caption className="sr-only">{chart.title}</caption>
        <thead>
          <tr className="border-b border-ink">
            <th scope="col" className="py-2 text-start">{chart.bars[0].month ? 'חודש' : 'קבוצה'}</th>
            <th scope="col" className="py-2 text-start">{chart.key === 'private' ? 'הצעות' : 'חוקים'}</th>
            {remarked && <th scope="col" className="py-2 text-start">הערה</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {chart.bars.map((bar) => {
            const address = listAddress(chart, bar)
            return (
              <tr key={bar.key}>
                <th scope="row" className="py-1 pe-3 text-start font-normal">{bar.label}</th>
                <td className="py-1 pe-3">
                  {address
                    ? <Link to={address} className="link inline-block min-h-7 min-w-11 content-center font-medium" aria-label={`${bar.label}: ${countLaws(bar.count)}`}>{bar.count.toLocaleString('he-IL')}</Link>
                    : bar.count.toLocaleString('he-IL')}
                </td>
                {remarked && <td className="py-1 text-ink-soft">{remark(bar)}</td>}
              </tr>
            )
          })}
        </tbody>
      </table>
    </details>
  )
}
