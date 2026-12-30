import { inWords, poleOf, sideMeans } from '../lib/labels'
import type { Axis, Tag, TagDetail } from '../lib/types'

export const strength = (tag: Tag, axis: Axis | undefined) => [inWords(tag), poleOf(tag, axis)].filter(Boolean).join(': ')

/** Why the law has a tag. What the side means comes last, so that nobody reads it as something the law does. */
export function Reason({ tag, axis }: { tag: TagDetail; axis: Axis | undefined }) {
  const means = sideMeans(axis, tag.direction)
  return (
    <>
      <p className="mt-1 text-ink-soft">{tag.explanation}</p>
      <blockquote className="mt-2 border-s-4 border-gold ps-4 font-law text-lg">„{tag.quote}”</blockquote>
      {means && <p className="mt-3 text-sm text-ink-soft">{means}</p>}
    </>
  )
}
