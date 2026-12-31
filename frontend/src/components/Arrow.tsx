import { useState } from 'react'
import { Link } from 'react-router'
import { AREAS, directionsOf, LEFT, NO_SIDE, OUR_SIDES, RIGHT, scoreOf, SIDED } from '../lib/labels'
import { useAxes, useLaw } from '../lib/queries'
import { arrowLength, type Mark, markInWords, markOf } from '../lib/score'
import type { Law, Tag } from '../lib/types'
import { Reason, strength } from './Reason'
import { REASONS_FAILED, REASONS_LOADING, Window } from './Window'

/** The height of every arrow, and how far its head reaches back. The same at every length. */
const HEIGHT = 10
const HEAD = 4

/** A line from `tail` to `tip`, in the picture's own coordinates: a smaller x is always further left on the screen. */
function Line({ tail, tip, colour }: { tail: number; tip: number; colour: string }) {
  const back = tip > tail ? -HEAD : HEAD
  const middle = HEIGHT / 2
  return <path data-tip={tip > tail ? 'right' : 'left'} stroke={colour} d={`M${tail} ${middle}H${tip}M${tip + back} ${middle - HEAD}L${tip} ${middle}L${tip + back} ${middle + HEAD}`} />
}

/**
 * The one mark for a direction, wherever the site shows one: an arrow as long as its score, a dot
 * for no direction, and a head at each end for a tie. It points to the same side of the screen in
 * Hebrew text too. Its name is only for screen readers.
 */
export function Arrow({ mark }: { mark: Mark }) {
  const length = arrowLength(mark)
  return (
    <svg role="img" aria-label={markInWords(mark)} style={{ direction: 'ltr' }} width={length} height={HEIGHT} viewBox={`0 0 ${length} ${HEIGHT}`}
      fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="inline-block shrink-0 align-middle">
      {mark === 'tie' ? (
        <>
          <Line tail={length / 2} tip={1} colour={LEFT.colour} />
          <Line tail={length / 2} tip={length - 1} colour={RIGHT.colour} />
        </>
      ) : mark === 0 ? <circle cx={length / 2} cy={HEIGHT / 2} r={length / 2} fill={NO_SIDE} />
        : mark < 0 ? <Line tail={length - 1} tip={1} colour={LEFT.colour} />
        : <Line tail={1} tip={length - 1} colour={RIGHT.colour} />}
    </svg>
  )
}

export const ArrowLink = ({ className = '' }: { className?: string }) => <Link to="/method#score" className={`link text-sm ${className}`}>מה החץ אומר</Link>

/** A finger needs 40 pixels, and the arrow doesn't grow for it. */
export const TOUCH = "relative before:absolute before:left-1/2 before:top-1/2 before:h-10 before:w-full before:min-w-10 before:-translate-x-1/2 before:-translate-y-1/2 before:content-['']"

type Marked = Pick<Law, 'id' | 'tags' | 'lean' | 'score'>

/** One area in a window: its name, its arrow and how clear the direction is. */
export const AreaHeading = ({ tag }: { tag: Tag }) => (
  <>
    <h3 className="flex items-center gap-2 font-semibold">{AREAS[tag.axis]} <Arrow mark={scoreOf(tag)!} /></h3>
    <p>{strength(tag, undefined)}</p>
  </>
)

export const WHERE = 'לאן החץ מצביע'

/** The reasons for the arrow of a law, area by area. */
function ArrowDialog({ law, onClose }: { law: Marked; onClose: () => void }) {
  const axes = useAxes().data
  const detail = useLaw(String(law.id))
  return (
    <Window title={WHERE} onClose={onClose}>
      {detail.data ? (
        <ul className="mt-3 divide-y divide-line">
          {directionsOf(detail.data.tags).filter(({ tag }) => SIDED.has(tag.axis)).map(({ tag }) => (
            <li key={tag.axis} className="py-4">
              <AreaHeading tag={tag} />
              <Reason tag={tag} axis={axes?.find((a) => a.key === tag.axis)} />
            </li>
          ))}
        </ul>
      ) : detail.isError ? <p className="mt-4">{REASONS_FAILED}</p>
        : <p role="status" data-loading className="mt-4 text-ink-soft">{REASONS_LOADING}</p>}
      <p className="mt-2 text-sm text-ink-soft">{OUR_SIDES}</p>
    </Window>
  )
}

/**
 * The arrow of a whole law, the same for every visitor. A tap opens the reasons. Nothing for a law
 * that isn't analysed, or whose only tag says its direction in its own words.
 */
export function LawArrow({ law }: { law: Marked }) {
  const [open, setOpen] = useState(false)
  const mark = markOf(law)
  if (mark === null) return null
  // No direction, so there are no reasons to open.
  if (mark === 0) return <span className="inline-flex h-6 items-center"><Arrow mark={mark} /></span>
  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className={`${TOUCH} me-2 inline-flex h-6 items-center rounded-sm`}><Arrow mark={mark} /></button>
      {open && <ArrowDialog law={law} onClose={() => setOpen(false)} />}
    </>
  )
}
