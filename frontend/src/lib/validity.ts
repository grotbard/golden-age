import { isOlder } from './covered'
import type { Law, Validity } from './types'

/** Today in Israel, YYYY-MM-DD, wherever the visitor is. */
export const israeliToday = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Jerusalem' })

/** The last date known, or null when a later law extended it and states none. */
export const lastDate = (v: Validity) => (v.extended_by ? v.extended_until : v.valid_until)

/** The date itself is still included. */
export const isBefore = (day: string | null, today = israeliToday()) => day !== null && day < today

/** A later law made it permanent, so its dates no longer say when it ends. */
export const isPermanent = (v: Validity) => v.outcome?.startsWith('permanent') ?? false

/** The whole law was set until a day that has passed. It may have been extended since. */
export const isPastDate = (law: Law, today = israeliToday()) =>
  law.validity?.scope === 'whole' && !isPermanent(law.validity) && isBefore(lastDate(law.validity), today)

/** The ruling that voided all of the law. */
export const voidedBy = (law: Law) => law.rulings?.find((r) => r.effect === 'void')

/**
 * Every law is in exactly one group: the first that fits of void, repealed and
 * past its date. "standing" says only that we found none of them.
 */
export type Group = 'standing' | 'past_date' | 'repealed' | 'void'
export const groupOf = (law: Law, today = israeliToday()): Group =>
  voidedBy(law) ? 'void' : law.repeal ? 'repealed' : isPastDate(law, today) ? 'past_date' : 'standing'

/** A law that was voided, repealed or passed its date, or that nobody checked since, is described as it was when passed. */
export const isDescribedAsPassed = (law: Law) => isOlder(law) || groupOf(law) !== 'standing'
