import { useState } from 'react'
import { useSession } from '../lib/session'
import type { Credit } from '../lib/types'

/** One frame and size with a photo or without, so nothing moves when it arrives. */
const FRAME = { small: 'size-16', large: 'size-40' }

/** Without a photo, or when it doesn't load: the same place for everyone, and nothing in it that says who. */
export function Photo({ address, name, size }: { address: string | null | undefined; name: string; size: keyof typeof FRAME }) {
  const [failed, setFailed] = useState<string>()
  const frame = `${FRAME[size]} shrink-0 overflow-hidden rounded border border-line bg-wash`
  if (!address || failed === address) {
    return <div className={`${frame} grid place-content-center text-center text-sm text-ink-soft`}>{size === 'large' ? 'אין תמונה' : <span aria-hidden>—</span>}</div>
  }
  const pixels = size === 'large' ? 320 : 128
  return (
    <div className={frame}>
      {/* In the list the name is beside it, and a second time would only be in the way. */}
      <img src={address} alt={size === 'large' ? name : ''} width={pixels} height={pixels} loading="lazy" decoding="async"
        className="size-full object-cover" onError={() => setFailed(address)} />
    </div>
  )
}

/** In a list. The year stands under an old photo, where nothing else says that it is old. */
export function SmallPhoto({ member }: { member: { first_name: string; last_name: string; small_photo: string | null; photo_year: string | null } }) {
  return (
    <div>
      <Photo address={member.small_photo} name={`${member.first_name} ${member.last_name}`} size="small" />
      <OldYear year={member.photo_year} />
    </div>
  )
}

const OLD_YEARS = 15

/** "לפני 2010" counts from 2010. */
function OldYear({ year }: { year: string | null }) {
  const last = Number(year?.match(/\d{4}/g)?.at(-1))
  if (!last || new Date().getFullYear() - last <= OLD_YEARS) return null
  return <p className="mt-0.5 w-16 text-center text-xs text-ink-soft"><span className="sr-only">שנת הצילום: </span>{year}</p>
}

const LICENCE_NAME: Record<string, string> = { 'Public domain': 'נחלת הכלל' }

function Terms({ credit }: { credit: Credit }) {
  const name = LICENCE_NAME[credit.licence] ?? <bdi dir="ltr">{credit.licence}</bdi>
  return (
    <>
      רישיון: {credit.licence_url ? <a href={credit.licence_url} target="_blank" rel="noreferrer" className="inline-block py-1 underline underline-offset-4">{name}</a> : name}
      {' · '}<a href={credit.source} target="_blank" rel="noreferrer" className="inline-block py-1 underline underline-offset-4">המקור בוויקישיתוף</a>
    </>
  )
}

export function PhotoCredit({ photo }: { photo: Credit }) {
  const contact = useSession().config?.contact
  return (
    <p className="mt-2 text-sm">
      {photo.author ? <>צילום: <bdi>{photo.author}</bdi></> : 'שם היוצר לא צוין במקור'}
      {' · '}{photo.year ?? 'שנת הצילום לא ידועה'}<br />
      <Terms credit={photo} /><br />
      התמונה נחתכה והוקטנה. התמונות הותאמו לחברי הכנסת לפי הכתוב במקור.
      {contact && <> מצאת טעות? כתבו לנו: <bdi>{contact}</bdi></>}
    </p>
  )
}

export function LogoCredit({ party, logo }: { party: string; logo: Credit }) {
  return (
    <li>
      {party}: {logo.author ? <>יצירה או העלאה: <bdi>{logo.author}</bdi></> : 'לא ידוע מי יצר'}{logo.year && ` · ${logo.year}`} · <Terms credit={logo} />
    </li>
  )
}
