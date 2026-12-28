import { Fragment, useDeferredValue } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ListSkeleton, LoadError } from '../components/Notes'
import { LogoNotes, PartyLabel } from '../components/PartyLabel'
import { OldYear, Photo } from '../components/Photo'
import { FIRST_COVERED_TERM } from '../lib/covered'
import { useAllMembers, useCommittees, useLegislators, useMinistersWithoutPage } from '../lib/queries'
import type { AnyMember, LegislatorItem } from '../lib/types'
import { useTitle } from '../lib/useTitle'
import { knessetsOf, partiesOf } from '../lib/votes'

const GOVERNMENT = [
  { value: 'members', label: 'בממשלה', has: (m: LegislatorItem) => m.in_government },
  { value: 'deputies', label: 'סגני שרים', has: (m: LegislatorItem) => m.role?.kind === 'deputy_minister' },
]

/** In the menu of Knessets. Empty: since the first covered one, as the page opens. */
const ALL = 'all'

export function LegislatorsPage() {
  useTitle('חברי הכנסת')
  const { data, isError, refetch } = useLegislators()
  const [params, setParams] = useSearchParams()
  const search = params.get('q') ?? ''
  const faction = params.get('faction') ?? ''
  const committee = params.get('committee') ?? ''
  const government = params.get('government') ?? ''
  const knesset = params.get('knesset') ?? ''
  const all = useAllMembers(data !== undefined)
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
  function choose(value: string) {
    setParams((p) => {
      // Those belong to the Knesset that was chosen before.
      for (const key of ['faction', 'committee', 'government']) p.delete(key)
      if (value) p.set('knesset', value)
      else p.delete('knesset')
      return p
    }, { replace: true })
  }

  const since = knesset === ''
  const inKnesset = (m: AnyMember) => m.knessets.find((k) => k.term === Number(knesset))
  const latest = Math.max(FIRST_COVERED_TERM, ...(data ?? []).flatMap((m) => m.factions).map((f) => f.term))
  // By the name on the label: a faction has another id in every Knesset, and often another name. In one
  // Knesset it is the name of that time.
  const factions = [...new Set(since ? (data ?? []).flatMap((m) => m.factions).map((f) => f.party)
    : (all.data ?? []).flatMap((m) => inKnesset(m)?.factions ?? []))].sort((a, b) => a.localeCompare(b, 'he'))
  const words = query.trim().split(/\s+/).filter(Boolean)
  const named = (m: { first_name: string; last_name: string }) => words.every((w) => `${m.first_name} ${m.last_name}`.includes(w))
  const found = !since ? [] : (data ?? []).filter((m) => named(m) &&
    (!faction || m.factions.some((f) => f.party === faction)) &&
    (!committee || m.committees.includes(Number(committee))) &&
    (!government || GOVERNMENT.find((g) => g.value === government)?.has(m)))
  const chosen = since ? [] : (all.data ?? []).filter((m) => named(m) &&
    (knesset === ALL || inKnesset(m)) && (!faction || inKnesset(m)?.factions.includes(faction)))
  // A search by name alone looks at everyone, whatever Knesset is chosen.
  const filtered = Boolean(faction || committee || government)
  const everyone = words.length > 0 && !filtered
  const here = new Set(since ? (data ?? []).map((m) => m.id) : chosen.map((m) => m.id))
  const elsewhere = everyone ? (all.data ?? []).filter((m) => named(m) && !here.has(m.id)) : []
  const waiting = (everyone || !since) && !all.data
  const count = found.length + chosen.length + elsewhere.length

  return (
    <div className="wrap py-10">
      <h1 className="text-title">חברי הכנסת</h1>
      <p className="mt-2 max-w-2xl text-lg">כל מי שכיהנו מאז הכנסת הראשונה. מהכנסת ה־{FIRST_COVERED_TERM} ואילך אפשר לראות גם איך הצביעו בהצבעה הסופית על כל חוק.</p>

      <div role="search" className="mt-6 grid max-w-5xl gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="font-medium">
            חיפוש לפי שם
            <input id="member-search" type="search" className="mt-1.5 block h-12 w-full rounded border border-ink/60 px-4 font-normal"
              aria-describedby={filtered ? undefined : 'search-covers'} value={search} onChange={(e) => filter('q', e.target.value)} />
          </label>
          {!filtered && <p id="search-covers" className="mt-1 text-sm text-ink-soft">החיפוש לפי שם הוא בכל הכנסות.</p>}
        </div>
        <label className="font-medium">
          כנסת
          <select id="member-knesset" className="mt-1.5 block h-12 w-full rounded border border-ink/60 bg-white px-3 font-normal"
            value={knesset} onChange={(e) => choose(e.target.value)}>
            <option value="">{`מהכנסת ה־${FIRST_COVERED_TERM} ואילך`}</option>
            <option value={ALL}>כל הכנסות</option>
            {Array.from({ length: latest }, (_, i) => latest - i).map((term) => <option key={term} value={term}>{`הכנסת ה־${term}`}</option>)}
          </select>
        </label>
        {knesset !== ALL && <label className="font-medium">
          {since ? 'סיעה, גם בעבר' : 'סיעה, בשם של אז'}
          <select id="member-faction" className="mt-1.5 block h-12 w-full rounded border border-ink/60 bg-white px-3 font-normal"
            value={faction} onChange={(e) => filter('faction', e.target.value)}>
            <option value="">כל הסיעות</option>
            {factions.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>}
        {since && committees.length > 0 && (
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
      {since && (government || data?.some((m) => m.in_government)) && (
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
            {all.isError && !all.data && (everyone || !since)
              ? <LoadError text={`לא הצלחנו לטעון את חברי הכנסת מלפני הכנסת ה־${FIRST_COVERED_TERM}.${since ? ' התוצאות כאן הן רק מאז.' : ''}`} onRetry={() => all.refetch()} />
              : waiting && <p role="status" className="mt-8 text-lg">{since ? 'מחפשים גם בכנסות הקודמות…' : 'טוענים את חברי הכנסת…'}</p>}
            {/* Never "no results" before everyone was looked at. */}
            {(count > 0 || !waiting) && <p role="status" className="mt-8 text-lg font-semibold">{count === 1 ? 'תוצאה אחת' : `${count.toLocaleString('he-IL')} תוצאות`}</p>}
            {count === 0 && !waiting && <button className="btn-primary mt-4" onClick={() => setParams({}, { replace: true })}>ניקוי הסינון</button>}
            {chosen.length > 0 && <Everyone members={chosen} term={Number(knesset) || null} />}
            {found.length > 0 && <ul className="mt-3 grid border-t-2 border-ink sm:grid-cols-2 sm:gap-x-10 lg:grid-cols-3">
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
            </ul>}
            {elsewhere.length > 0 && (
              <section className="mt-8">
                <h2 className="text-heading">{since ? `לפני הכנסת ה־${FIRST_COVERED_TERM}` : 'בכנסות אחרות'} ({elsewhere.length})</h2>
                <Everyone members={elsewhere} term={null} />
              </section>
            )}
            <div className="mt-6"><LogoNotes names={found.flatMap((m) => m.factions.map((f) => f.party))} /></div>
            {government === 'members' && missing.length > 0 && (
              <p className="mt-4">
                בממשלה גם, ולא כיהנו בכנסת מאז הכנסת ה־{FIRST_COVERED_TERM}: {missing.map((p, i) => (
                  <Fragment key={p.name}>
                    {i > 0 && ', '}{p.id === null ? p.name : <Link to={`/legislators/${p.id}`} className="link">{p.name}</Link>} ({p.titles.join(' · ')})
                  </Fragment>
                ))}.
              </p>
            )}
          </>
        )}
    </div>
  )
}

/** Without photos, which we only have since the first covered Knesset. The Knessets also tell apart two people of one name. */
function Everyone({ members, term }: { members: AnyMember[]; term: number | null }) {
  return (
    <ul className="mt-3 grid border-t-2 border-ink sm:grid-cols-2 sm:gap-x-10 lg:grid-cols-3">
      {members.map((m) => {
        const factions = term ? m.knessets.find((k) => k.term === term)!.factions : (m.knessets[0]?.factions.slice(-1) ?? [])
        return (
          <li key={m.id} className="border-b border-line py-3">
            <Link to={`/legislators/${m.id}`} className="inline-block py-1 text-lg font-semibold decoration-gold decoration-[3px] underline-offset-4 hover:underline">
              {m.first_name} {m.last_name}
            </Link>
            <p>{knessetsOf(m.knessets.map((k) => k.term))}</p>
            {factions.length > 0 && <p className="text-ink-soft">{factions.join(' · ')}</p>}
          </li>
        )
      })}
    </ul>
  )
}
