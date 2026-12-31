import { DIRECTIONS, inWords, OUR_SIDES, SIDED, sideMeans } from '../lib/labels'
import { useAxes, useLaw } from '../lib/queries'
import type { Tag } from '../lib/types'
import { AreaHeading, WHERE } from './Arrow'
import { REASONS_FAILED, REASONS_LOADING, Window } from './Window'

/** What the direction of one area means, and why this law has it. */
export function DirectionDialog({ lawId, tag, onClose }: { lawId: number; tag: Tag; onClose: () => void }) {
  const axis = useAxes().data?.find((a) => a.key === tag.axis)
  const law = useLaw(String(lawId))
  const evidence = law.data?.tags.find((t) => t.axis === tag.axis)
  const label = DIRECTIONS[tag.axis][tag.direction < 0 ? 0 : 1]
  const sided = SIDED.has(tag.axis)

  return (
    <Window title={sided ? WHERE : label.name} onClose={onClose}>
      {sided ? <div className="mt-3"><AreaHeading tag={tag} /></div> : <p className="mt-1">{inWords(tag)}</p>}
      {evidence ? (
        <>
          <p className="mt-4">{evidence.explanation}</p>
          <blockquote className="mt-2 border-s-4 border-gold ps-4 font-law text-lg">„{evidence.quote}”</blockquote>
        </>
      ) : law.isError ? <p className="mt-4">{REASONS_FAILED}</p>
        : <p role="status" data-loading className="mt-4 text-ink-soft">{REASONS_LOADING}</p>}
      {axis && !sided && (
        <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4">
          {([[1, axis.positive_pole], [0, axis.negative_pole]] as const).map(([side, pole]) => {
            const one = DIRECTIONS[tag.axis][side]
            return (
              <div key={side}>
                <dt className="font-semibold"><span aria-hidden className="me-1.5 inline-block h-3 w-3 rounded-full" style={{ backgroundColor: one.colour }} />{one.name}</dt>
                {pole !== one.name && <dd className="mt-1">{pole}</dd>}
              </div>
            )
          })}
        </dl>
      )}
      {sided && (
        <div className="mt-5 space-y-2 border-t border-line pt-4 text-sm text-ink-soft">
          {/* Definitions, each once: the side of this law first. */}
          {[false, true].map((other) => <p key={String(other)}>{sideMeans(axis, tag.direction, other)}</p>)}
          <p>{OUR_SIDES}</p>
        </div>
      )}
    </Window>
  )
}
