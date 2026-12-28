import { useState } from 'react'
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
  return (
    <p className="mt-2 text-sm">
      {photo.author ? <>צילום: <bdi>{photo.author}</bdi></> : 'לא ידוע מי צילם'}
      {' · '}{photo.year ?? 'שנת הצילום לא ידועה'}<br />
      <Terms credit={photo} /><br />
      התמונה נחתכה והוקטנה.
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
