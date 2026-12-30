import { useState } from 'react'
import { directionsOf, LEFT, OUR_SIDES, RIGHT, SIDED, toneOf } from '../lib/labels'
import { useAxes, useLaw } from '../lib/queries'
import { againstInWords, leanOf, SCORES, scoreInWords, TIE } from '../lib/score'
import type { Law } from '../lib/types'
import { Reason, strength } from './Reason'
import { REASONS_FAILED, REASONS_LOADING, Window } from './Window'

type Labelled = Pick<Law, 'id' | 'tags' | 'lean' | 'score' | 'against'>

/** Five points and nothing between them, the left on the left also in Hebrew text. The label beside it says the same. */
function Scale({ score }: { score: number }) {
  return (
    <span aria-hidden dir="ltr" className="inline-flex shrink-0 items-center gap-1.5 text-xs text-ink">
      −1
      {SCORES.map((one) => {
        const { ground, border } = toneOf(one)
        return <span key={one} className={`rounded-full border-[1.5px] ${one === score ? 'h-4 w-4 ring-2 ring-ink ring-offset-1' : 'h-2.5 w-2.5'}`}
          style={{ backgroundColor: ground, borderColor: border }} />
      })}
      +1
    </span>
  )
}

/** The reasons for the side of a law, area by area. */
function LawDialog({ law, title, onClose }: { law: Labelled; title: string; onClose: () => void }) {
  const axes = useAxes().data
  const detail = useLaw(String(law.id))
  return (
    <Window title={title} onClose={onClose}>
      {detail.data ? (
        <ul className="mt-3 divide-y divide-line">
          {directionsOf(detail.data.tags).filter(({ tag }) => SIDED.has(tag.axis)).map(({ tag, label }) => {
            const axis = axes?.find((a) => a.key === tag.axis)
            return (
              <li key={tag.axis} className="py-4">
                <h3 className="font-semibold">{label.name}</h3>
                <p>{strength(tag, axis)}</p>
                <Reason tag={tag} axis={axis} />
              </li>
            )
          })}
        </ul>
      ) : detail.isError ? <p className="mt-4">{REASONS_FAILED}</p>
        : <p role="status" data-loading className="mt-4 text-ink-soft">{REASONS_LOADING}</p>}
      <p className="mt-2 text-sm text-ink-soft">{OUR_SIDES}</p>
    </Window>
  )
}

/**
 * The one label of a whole law: its side and its score, the same for every visitor. The biggest of
 * the tags. A tap opens the reasons. Nothing for a law that isn't analysed, or whose only tag says
 * its direction in its own words.
 */
export function LawLabel({ law }: { law: Labelled }) {
  const [open, setOpen] = useState(false)
  const tie = leanOf(law) === 'tie'
  const words = tie ? TIE : scoreInWords(law)
  if (words === null) return null
  const { ground, text, border } = toneOf(law.score ?? 0)
  const size = 'min-h-10 rounded-full border-2 text-lg font-bold leading-tight'
  const press = 'ground hover:ring-2 hover:ring-ink hover:ring-offset-1'
  return (
    <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1.5">
      {tie ? (
        <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className={`inline-flex items-stretch overflow-hidden border-transparent text-white ${size} ${press}`}>
          {/* The right half is on the right. */}
          <span className="flex items-center pe-1 ps-4" style={{ backgroundColor: RIGHT.colour }}>גם {RIGHT.name}</span>{' '}
          <span className="flex items-center pe-4 ps-1" style={{ backgroundColor: LEFT.colour }}>וגם {LEFT.name}</span>
        </button>
      ) : law.score ? (
        <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className={`px-4 ${size} ${press}`}
          style={{ backgroundColor: ground, color: text, borderColor: border }}>{words}</button>
      ) : (
        // No direction, so there are no reasons to open.
        <span className={`inline-flex items-center px-4 ${size}`} style={{ backgroundColor: ground, color: text, borderColor: border }}>{words}</span>
      )}
      {typeof law.score === 'number' && <Scale score={law.score} />}
      {open && <LawDialog law={law} title={words} onClose={() => setOpen(false)} />}
    </span>
  )
}

/** On the page of a law: where it goes to the other side, but less strongly. */
export function Against({ law }: { law: Labelled }) {
  const said = againstInWords(law)
  return said.length > 0 && <p className="mt-2 font-medium">{said.join('; ')}</p>
}
