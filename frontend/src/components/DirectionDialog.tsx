import { useEffect, useId, useRef } from 'react'
import { DIRECTIONS, inWords, OUR_SIDES, SIDED, sideMeans } from '../lib/labels'
import { useAxes, useLaw } from '../lib/queries'
import type { Tag } from '../lib/types'
import { NotReviewed } from './Notes'

/** What one direction tag means, and why this law has it. The browser's own dialog: it holds the
 * keyboard inside, closes with Esc and gives the focus back to the tag. */
export function DirectionDialog({ lawId, tag, onClose }: { lawId: number; tag: Tag; onClose: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  const title = useId()
  const axis = useAxes().data?.find((a) => a.key === tag.axis)
  const law = useLaw(String(lawId))
  const evidence = law.data?.tags.find((t) => t.axis === tag.axis)
  const label = DIRECTIONS[tag.axis][tag.direction < 0 ? 0 : 1]
  const sided = SIDED.has(tag.axis)
  useEffect(() => {
    box.current?.showModal()
    // Read from its name on, and not from the first link.
    box.current?.querySelector('h2')?.focus()
  }, [])

  return (
    <dialog ref={box} aria-labelledby={title} onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && box.current?.close()}
      className="w-[min(36rem,calc(100vw-2rem))] rounded bg-white p-0 text-start text-ink backdrop:bg-ink/50">
      <div className="p-5 sm:p-6">
        <h2 id={title} tabIndex={-1} className="text-heading outline-none">{label.name}</h2>
        <p className="mt-1">{inWords(tag)}</p>
        {evidence ? (
          <>
            <p className="mt-4">{evidence.explanation}</p>
            <blockquote className="mt-2 border-s-4 border-gold ps-4 font-law text-lg">„{evidence.quote}”</blockquote>
          </>
        ) : law.isError ? <p className="mt-4">לא הצלחנו לטעון את ההסבר והציטוט. הם נמצאים גם בדף החוק.</p>
          : <p role="status" data-loading className="mt-4 text-ink-soft">טוען את ההסבר</p>}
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
            {[tag.direction, -tag.direction].map((side) => <p key={side}>{sideMeans(axis, side)}</p>)}
            <p>{OUR_SIDES}</p>
          </div>
        )}
        <div className="mt-2"><NotReviewed /></div>
        <button type="button" className="btn-primary mt-5" onClick={() => box.current?.close()}>סגירה</button>
      </div>
    </dialog>
  )
}
