import { useState } from 'react'
import { basicLaw } from '../lib/basicLaw'
import { countLaws } from '../lib/format'
import { AREAS, BASIC_LAW, CHOSEN, directionsOf, type Ending, ENDINGS, GROUND, type Label, OFFICIAL, scoreOf, SIDED, tint, type Topic, TOPIC_KEYS, TOPICS, topicsOf } from '../lib/labels'
import type { Mark } from '../lib/score'
import type { Law, Tag } from '../lib/types'
import { Arrow, LawArrow, TOUCH } from './Arrow'
import { BasicLawLabel } from './BasicLawLabel'
import { DirectionDialog } from './DirectionDialog'

const Square = ({ colour }: { colour: string }) => (
  <span aria-hidden className="h-3 w-3 shrink-0 rounded-[2px]" style={{ backgroundColor: colour }} />
)

/** Where a law moves things in one area: its name and its own arrow, or a tag that says it in words. It opens its definition. */
function DirectionTag({ lawId, tag, label, named }: { lawId: number; tag: Tag; label: Label; named: boolean }) {
  const [open, setOpen] = useState(false)
  const score = scoreOf(tag)
  return (
    <>
      {score === null ? (
        <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)}
          className="ground min-h-8 rounded-full px-3 text-start text-sm font-semibold text-white hover:ring-2 hover:ring-ink hover:ring-offset-1"
          style={{ backgroundColor: label.colour }}>{label.name}</button>
      ) : (
        <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)}
          className={`${TOUCH} me-2 inline-flex min-h-8 items-center gap-1.5 rounded-sm text-sm font-semibold`}>{named && <>{AREAS[tag.axis]} </>}<Arrow mark={score} /></button>
      )}
      {open && <DirectionDialog lawId={lawId} tag={tag} onClose={() => setOpen(false)} />}
    </>
  )
}

/** `named` is off where the name of the area stands beside it. */
export function DirectionTags({ lawId, tags, named = true }: { lawId: number; tags: Tag[]; named?: boolean }) {
  const found = directionsOf(tags)
  if (!found.length) return null
  return (
    <ul aria-label="כיוונים" className="flex flex-wrap items-center gap-1.5">
      {found.map(({ tag, label }) => <li key={tag.axis}><DirectionTag lawId={lawId} tag={tag} label={label} named={named} /></li>)}
    </ul>
  )
}

/** What a law is about. */
export function TopicTag({ topic }: { topic: Topic }) {
  const { name, colour } = TOPICS[topic]
  return (
    <span className="inline-flex items-center gap-1.5 rounded border-[1.5px] px-2 py-0.5 text-sm font-semibold text-ink"
      style={{ borderColor: colour, backgroundColor: tint(colour, GROUND) }}>
      <Square colour={colour} />{name}
    </span>
  )
}

export function TopicTags({ topics }: { topics: Topic[] }) {
  if (!topics.length) return null
  return (
    <ul aria-label="נושאים" className="flex flex-wrap gap-1.5">
      {topics.map((topic) => <li key={topic}><TopicTag topic={topic} /></li>)}
    </ul>
  )
}

/** What became of a law. */
export function EndingLabel({ ending }: { ending: Ending }) {
  const { name, colour } = ENDINGS[ending]
  return <strong className="ground inline-block rounded px-2 py-0.5 text-sm font-semibold text-white" style={{ backgroundColor: colour }}>{name}</strong>
}

/** What the Knesset's list says of an older law, never taken for our own finding. */
export function OfficialLabel({ status }: { status: keyof typeof OFFICIAL }) {
  const { name, colour } = OFFICIAL[status]
  return <strong className="inline-block rounded border-2 bg-white px-2 text-sm font-semibold text-ink" style={{ borderColor: colour }}>{name}</strong>
}

/** The line under a law's name, the same wherever a law is shown. Nothing for a law with none of them. */
export function LawTags({ law, className = 'mt-2' }: { law: Pick<Law, 'id' | 'title' | 'domains' | 'our_topics' | 'tags' | 'lean' | 'score'>; className?: string }) {
  // The other areas are behind the law's own arrow.
  const inOwnWords = law.tags.filter((tag) => !SIDED.has(tag.axis))
  if (!basicLaw(law.title) && !topicsOf(law).length && !directionsOf(law.tags).length && typeof law.score !== 'number') return null
  return (
    <div className={`flex flex-wrap items-center gap-1.5 ${className}`}>
      <LawArrow law={law} />
      <DirectionTags lawId={law.id} tags={inOwnWords} />
      <BasicLawLabel title={law.title} />
      <TopicTags topics={topicsOf(law)} />
    </div>
  )
}

/** The value in the address for laws without a topic. */
export const NO_TOPIC = 'none'

const PRESSED = 'ring-2 ring-ink ring-offset-2'
const CHIP = 'inline-flex min-h-11 items-center gap-1.5 rounded border-[1.5px] px-2.5 py-1 font-semibold'
const Count = ({ count }: { count: number }) => (
  <span aria-label={countLaws(count)} className="font-normal">{count.toLocaleString('he-IL')}</span>
)

/** The list's filter, made of the same tags. A second tap on the chosen one removes it. */
export function TopicFilter({ value, counts, onChange }: { value: string; counts: Record<string, number>; onChange: (value: string) => void }) {
  const button = (key: string, name: string, colour?: string) => {
    const chosen = value === key
    return (
      <button key={key} type="button" aria-pressed={chosen} onClick={() => onChange(chosen ? '' : key)}
        className={`${CHIP} text-ink ${chosen ? PRESSED : 'hover:ring-1 hover:ring-ink'} ${colour ? '' : 'border-dashed border-ink-soft'}`}
        style={colour ? { borderColor: colour, backgroundColor: tint(colour, chosen ? CHOSEN : GROUND) } : undefined}>
        {chosen ? <span aria-hidden>✓</span> : colour && <Square colour={colour} />}
        {name} <Count count={counts[key]} />
      </button>
    )
  }
  return (
    <div role="group" aria-label="נושא" className="mt-4">
      <p aria-hidden className="font-medium">נושא</p>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {TOPIC_KEYS.filter((key) => counts[key] > 0).map((key) => button(key, TOPICS[key].name, TOPICS[key].colour))}
        {counts[NO_TOPIC] > 0 && button(NO_TOPIC, 'בלי נושא')}
      </div>
    </div>
  )
}

/** Directions or lengths, shown by the arrows themselves. A second tap on the chosen one removes it. */
export function ArrowFilter({ label, value, options, onChange }: {
  label: string
  value: string
  options: { value: string; mark: Mark; count: number }[]
  onChange: (value: string) => void
}) {
  return (
    <div role="group" aria-label={label} className="mt-4">
      <p aria-hidden className="font-medium">{label}</p>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {options.map(({ value: key, mark, count }) => {
          const chosen = value === key
          return (
            <button key={key} type="button" aria-pressed={chosen} onClick={() => onChange(chosen ? '' : key)}
              className={`${CHIP} min-w-14 justify-center border-line text-ink ${chosen ? PRESSED : 'hover:ring-1 hover:ring-ink'}`}>
              {chosen && <span aria-hidden>✓</span>}<Arrow mark={mark} /> <Count count={count} />
            </button>
          )
        })}
      </div>
    </div>
  )
}

export interface LabelChoice {
  key: string
  name: string
  colour: string
  count: number
  chosen: boolean
}
/** Basic Laws and what became of a law, in the colours of their labels. Each is on or off by itself. */
export function LabelFilter({ choices, onChange }: { choices: LabelChoice[]; onChange: (key: string, on: boolean) => void }) {
  if (!choices.length) return null
  return (
    <div role="group" aria-label="סוג ומצב" className="mt-4">
      <p aria-hidden className="font-medium">סוג ומצב</p>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {choices.map(({ key, name, colour, count, chosen }) => (
          <button key={key} type="button" aria-pressed={chosen} onClick={() => onChange(key, !chosen)}
            className={`${CHIP} ${colour === BASIC_LAW ? 'border-ink text-ink' : 'border-transparent text-white'} ${chosen ? PRESSED : 'hover:ring-1 hover:ring-ink hover:ring-offset-1'}`}
            style={{ backgroundColor: colour }}>
            {chosen && <span aria-hidden>✓</span>}{name} <Count count={count} />
          </button>
        ))}
      </div>
    </div>
  )
}
