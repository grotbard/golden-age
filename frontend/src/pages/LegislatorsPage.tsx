import { useDeferredValue } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ListSkeleton, LoadError } from '../components/Notes'
import { LogoNotes, PartyLabel } from '../components/PartyLabel'
import { OldYear, Photo } from '../components/Photo'
import { FIRST_COVERED_DAY, FIRST_COVERED_TERM } from '../lib/covered'
import { useCommittees, useLegislators, useMinistersWithoutPage } from '../lib/queries'
import type { LegislatorItem } from '../lib/types'
import { useTitle } from '../lib/useTitle'
import { partiesOf } from '../lib/votes'

const GOVERNMENT = [
  { value: 'members', label: 'בממשלה', has: (m: LegislatorItem) => m.in_government },
  { value: 'deputies', label: 'סגני שרים', has: (m: LegislatorItem) => m.role?.kind === 'deputy_minister' },
]

const NO_EARLIER = `הרשימה מתחילה בכנסת ה־${FIRST_COVERED_TERM} (${FIRST_COVERED_DAY.slice(0, 4)}). חברי הכנסת מהכנסות הקודמות יתווספו בהמשך.`

export function LegislatorsPage() {
  useTitle('חברי הכנסת')
  const { data, isError, refetch } = useLegislators()
  const [params, setParams] = useSearchParams()
  const search = params.get('q') ?? ''
  const faction = params.get('faction') ?? ''
  const committee = params.get('committee') ?? ''
  const government = params.get('government') ?? ''
  const committees = useCommittees().data ?? []
  const missing = useMinistersWithoutPage().data ?? []
  const query = useDeferredValue(search)

  function filter(key: 'q' | 'faction' | 'committee' | 'government', value: string) {
    setParams((p) => {
      if (value) p.set(key, value)
      else p.delete(key)
      return p
    }, { replace: true })
  }

  // By the name on the label: a faction has another id in every Knesset, and often another name.
  const factions = [...new Set((data ?? []).flatMap((m) => m.factions).map((f) => f.party))].sort((a, b) => a.localeCompare(b, 'he'))
  const words = query.trim().split(/\s+/).filter(Boolean)
  const found = (data ?? []).filter((m) =>
    words.every((w) => `${m.first_name} ${m.last_name}`.includes(w)) &&
    (!faction || m.factions.some((f) => f.party === faction)) &&
    (!committee || m.committees.includes(Number(committee))) &&
    (!government || GOVERNMENT.find((g) => g.value === government)?.has(m)))

  return (
    <div className="wrap py-10">
      <h1 className="text-title">חברי הכנסת</h1>
      <p className="mt-2 max-w-2xl text-lg">כל מי שכיהנו מאז תחילת הכנסת ה־25, ואיך הצביעו בהצבעה הסופית על כל חוק.</p>
      <p className="mt-1 max-w-2xl text-ink-soft">{NO_EARLIER}</p>

      <div role="search" className="mt-6 grid max-w-5xl gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className="font-medium">
          חיפוש לפי שם
          <input id="member-search" type="search" className="mt-1.5 block h-12 w-full rounded border border-ink/60 px-4 font-normal"
            value={search} onChange={(e) => filter('q', e.target.value)} />
        </label>
        <label className="font-medium">
          סיעה, גם בעבר
          <select id="member-faction" className="mt-1.5 block h-12 w-full rounded border border-ink/60 bg-white px-3 font-normal"
            value={faction} onChange={(e) => filter('faction', e.target.value)}>
            <option value="">כל הסיעות</option>
            {factions.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
        {committees.length > 0 && (
          <label className="font-medium">
            ועדה, כעת
            <select id="member-committee" className="mt-1.5 block h-12 w-full rounded border border-ink/60 bg-white px-3 font-normal"
              value={committee} onChange={(e) => filter('committee', e.target.value)}>
              <option value="">כל הוועדות</option>
              {committees.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
        )}
      </div>
      {(government || data?.some((m) => m.in_government)) && (
        <div role="group" aria-label="ממשלה" className="mt-4">
          <div className="flex flex-wrap gap-2">
            {GOVERNMENT.map(({ value, label, has }) => (
              <button key={value} type="button" className="pill" aria-pressed={government === value}
                onClick={() => filter('government', government === value ? '' : value)}>
                {government === value && <span aria-hidden>✓</span>}
                {label} <span>{data?.filter(has).length}</span>
              </button>
            ))}
          </div>
          <p className="mt-2 text-sm text-ink-soft">סגני שרים אינם חברי הממשלה.</p>
        </div>
      )}
      {committee && <p className="mt-3"><Link to={`/committees/${committee}`} className="link inline-block py-1">לדף הוועדה, גם עם מי שהיו בה בעבר</Link></p>}

      {isError ? <LoadError text="לא הצלחנו לטעון את חברי הכנסת." onRetry={() => refetch()} />
        : !data ? <ListSkeleton text="טוען את חברי הכנסת…" />
        : data.length === 0 ? <p className="mt-8 text-lg">עוד לא טענו את נתוני ההצבעות.</p>
        : (
          <>
            <p role="status" className="mt-8 text-lg font-semibold">{found.length === 1 ? 'תוצאה אחת' : `${found.length} תוצאות`}</p>
            {found.length === 0 && (
              <>
                {search && <p className="mt-2 max-w-2xl">{NO_EARLIER}</p>}
                <button className="btn-primary mt-4" onClick={() => setParams({}, { replace: true })}>ניקוי הסינון</button>
              </>
            )}
            <ul className="mt-3 grid border-t-2 border-ink sm:grid-cols-2 sm:gap-x-10 lg:grid-cols-3">
              {found.map((m) => (
                <li key={m.id} className="flex gap-3 border-b border-line py-3">
                  <div>
                    <Photo address={m.small_photo} name={`${m.first_name} ${m.last_name}`} size="small" />
                    <OldYear year={m.photo_year} />
                  </div>
                  <div className="min-w-0">
                    <Link to={`/legislators/${m.id}`} className="inline-block py-1 text-lg font-semibold decoration-gold decoration-[3px] underline-offset-4 hover:underline">
                      {m.first_name} {m.last_name}
                    </Link>
                    {m.government_titles.length > 0 ? <p>{m.government_titles.join(' · ')}</p>
                      : m.role && <p>{m.role.title}{m.role.kind === 'committee_chair' && `, ${m.role.at}`}</p>}
                    {m.factions.length > 0 && (
                      <ul aria-label="סיעות, מהאחרונה לראשונה" className="mt-1 flex flex-wrap gap-1.5 text-sm">
                        {partiesOf(m.factions).map((p) => <li key={p.name} className="max-w-full"><PartyLabel name={p.name} /></li>)}
                      </ul>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <div className="mt-6"><LogoNotes names={found.flatMap((m) => m.factions.map((f) => f.party))} /></div>
            {government === 'members' && missing.length > 0 && (
              <p className="mt-4">
                בממשלה גם, בלי פרופיל באתר כי לא כיהנו בכנסת מאז הכנסת ה־{FIRST_COVERED_TERM}: {missing.map((p) => `${p.name} (${p.titles.join(' · ')})`).join(', ')}.
              </p>
            )}
          </>
        )}
    </div>
  )
}
