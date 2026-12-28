import { useState } from 'react'
import { Link, useLocation, useNavigationType, useParams, useSearchParams } from 'react-router'
import { Choices } from '../components/Choices'
import { ListSkeleton, LoadError } from '../components/Notes'
import { LogoNotes, PartyLabel } from '../components/PartyLabel'
import { Photo, PhotoCredit } from '../components/Photo'
import { MAY_LEAVE, RoleHistory } from '../components/Roles'
import { EndedLabel } from '../components/RulingNotice'
import { LawTags } from '../components/Tags'
import { Totals } from '../components/VoteSection'
import { ApiError } from '../lib/api'
import { FIRST_COVERED_DAY, FIRST_COVERED_TERM } from '../lib/covered'
import { countLaws, formatDate } from '../lib/format'
import { readPlace, writePlace } from '../lib/listState'
import { useAxes, useLaws, useLegislator } from '../lib/queries'
import { splitTitle } from '../lib/title'
import type { FactionPeriod, LawVoteItem, Legislator, Period } from '../lib/types'
import { historyEntry } from '../lib/useScroll'
import { useTitle } from '../lib/useTitle'
import { NOT_RECORDED, partiesOf, RESULT_NAME, RESULTS, WHY_NOT_RECORDED } from '../lib/votes'

const PAGE = 30
const NONE = 'none'
const kind = (v: LawVoteItem) => v.result ?? NONE
const LABEL: Record<string, string> = { ...RESULT_NAME, [NONE]: NOT_RECORDED }
const dates = ({ start, end }: Period) => (end ? `${formatDate(start)} עד ${formatDate(end)}` : `מ־${formatDate(start)}`)
const served = ({ start, end }: Period) =>
  start === FIRST_COVERED_DAY ? `מתחילת הכנסת ה־${FIRST_COVERED_TERM}${end ? ` עד ${formatDate(end)}` : ''}` : dates({ start, end })

export function LegislatorPage() {
  const { id = '' } = useParams()
  const { data: member, error, refetch } = useLegislator(id)
  const missing = error instanceof ApiError && error.status === 404
  const name = member && `${member.first_name} ${member.last_name}`
  useTitle(missing ? 'הדף לא נמצא' : (name ?? 'חברי הכנסת'))

  if (error) {
    return (
      <div className="wrap py-16">
        <h1 className="text-title">{missing ? 'אין אצלנו חבר או חברת כנסת בכתובת הזאת' : 'הדף לא נטען'}</h1>
        {!missing && <LoadError text="לא הצלחנו לטעון את ההצבעות. ייתכן שזו תקלה זמנית." onRetry={() => refetch()} />}
        <Link to="/legislators" className="link mt-5 inline-block min-h-11 content-center font-medium">לכל חברי הכנסת</Link>
      </div>
    )
  }
  if (!member) return <div className="wrap py-10"><h1 className="sr-only">חברי הכנסת</h1><ListSkeleton /></div>

  const held = member.votes.length
  const offices = member.roles.filter((r) => !r.end && !r.committee).map((r) => r.title)
  const outside = member.service.every((p) => p.end)
  // Someone of 1950 isn't in the Knesset now, and nobody would think so. A minister may be both.
  const sayOutside = outside && (member.covered || offices.length > 0)
  const [recent, older] = [member.factions.filter((f) => f.term >= FIRST_COVERED_TERM), member.factions.filter((f) => f.term < FIRST_COVERED_TERM)]
  return (
    <>
      <header className="bg-gold">
        <div className="wrap pb-7 pt-2">
          <Link to="/legislators" className="link inline-block min-h-11 content-center decoration-ink/60">לכל חברי הכנסת</Link>
          <div className="flex flex-col gap-x-6 gap-y-3 sm:flex-row">
            <Photo address={member.photo?.address} name={name!} size="large" />
            <div className="min-w-0">
              <h1 className="text-title">{name}</h1>
              {offices.length > 0 && <p className="mt-2 max-w-4xl text-lg font-semibold">{offices.join(' · ')}</p>}
              {/* Two separate facts: a minister can go on without being a member. */}
              {sayOutside && <p className="mt-1">כעת לא בין חברי הכנסת.{member.covered && offices.length > 0 && ` ${MAY_LEAVE}`}</p>}
            </div>
          </div>
          {member.photo && <PhotoCredit photo={member.photo} />}
          <div className="mt-3 grid gap-x-12 gap-y-4 sm:grid-cols-2">
            {member.factions.length > 0 && (
              <section>
                <h2 className="font-semibold">סיעות, מהאחרונה לראשונה</h2>
                {recent.length > 0 && <Factions factions={recent} />}
                {/* Folded like the older roles, for whoever also has newer ones. */}
                {older.length > 0 && (recent.length === 0 ? <OlderFactions factions={older} /> : (
                  <details className="mt-2">
                    <summary className="min-h-11 cursor-pointer content-center font-medium">לפני הכנסת ה־{FIRST_COVERED_TERM}</summary>
                    <OlderFactions factions={older} />
                  </details>
                ))}
              </section>
            )}
            {/* What was before is known only once it was read. */}
            {member.older_checked_on ? <History title="כהונה בכנסת" rows={member.service.map((p) => [dates(p)])} /> : (
              <div>
                <History title={`כהונה בכנסת מאז הכנסת ה־${FIRST_COVERED_TERM}`} rows={member.service.map((p) => [served(p)])} />
                <p className="mt-1 text-sm">כהונה בכנסות קודמות עוד לא מוצגת כאן.</p>
              </div>
            )}
          </div>
        </div>
      </header>
      <div className="wrap pt-10">
        <RoleHistory member={member} />
        <div className="mt-6"><LogoNotes names={recent.map((f) => f.party)} /></div>
      </div>
      <div className="wrap pt-12">
        <h2 className="text-heading">ההצבעות הסופיות על חוקים</h2>
        {!member.covered ? <p className="mt-3 max-w-[42rem] text-lg">באתר יש הצבעות רק מהכנסת ה־{FIRST_COVERED_TERM} ואילך, ולכן אין כאן הצבעות של {name}.</p>
          : held === 0 ? <p className="mt-3 text-lg">מאז הכנסת ה־{FIRST_COVERED_TERM} לא נערכה הצבעה סופית שנרשמה לפי שמות בזמן הכהונה.</p> : (
          <>
            <div className="mt-4"><Totals totals={member.totals} /></div>
            <p className="mt-4 text-lg font-semibold">
              רישום ב־{member.totals.recorded} מתוך {held} הצבעות סופיות שנערכו בזמן הכהונה, מאז הכנסת ה־{FIRST_COVERED_TERM}.
            </p>
            <p className="mt-1 max-w-[42rem] text-ink-soft">
              נספרות רק הצבעות בקריאה שלישית מהכנסת ה־{FIRST_COVERED_TERM} ואילך שנרשמו לפי שמות. {WHY_NOT_RECORDED}
            </p>
            <Votes member={member} />
          </>
        )}
        {member.replaced.length > 0 && (
          <section className="pt-12">
            <h2 className="text-heading">הצבעות ביום שבו הכהונה התחילה או הסתיימה</h2>
            <p className="mt-1 max-w-[42rem] text-ink-soft">המאגר לא מציין שעה, ולכן לא ידוע אם הכהונה כללה את ההצבעות האלה. הן לא נספרות.</p>
            <List votes={member.replaced} />
          </section>
        )}
      </div>
    </>
  )
}

function History({ title, rows }: { title: string; rows: string[][] }) {
  return (
    <section>
      <h2 className="font-semibold">{title}</h2>
      <ul>{rows.map((row) => <li key={row.join()}>{row.join(', ')}</li>)}</ul>
    </section>
  )
}

function Votes({ member }: { member: Legislator }) {
  const laws = useLaws()
  const axes = useAxes()
  const [params, setParams] = useSearchParams()
  const entry = historyEntry(useLocation())
  const returning = useNavigationType() === 'POP'
  const [shown, setShown] = useState(() => (returning && readPlace(entry)?.shown) || PAGE)
  const vote = params.get('vote') ?? ''
  const topic = params.get('topic') ?? ''

  const byId = new Map(laws.data?.map((l) => [l.id, l]))
  const about = (v: LawVoteItem, axis: string) => Boolean(byId.get(v.law_id)?.tags.some((t) => t.axis === axis))
  const topics = (axes.data ?? [])
    .map((a) => ({ value: a.key, label: a.name, count: member.votes.filter((v) => about(v, a.key)).length }))
    .filter((t) => t.count > 0)
  const found = member.votes.filter((v) => (!vote || kind(v) === vote) && (!topic || about(v, topic)))

  function filter(key: 'vote' | 'topic', value: string) {
    setShown(PAGE)
    setParams((p) => {
      if (value) p.set(key, value)
      else p.delete(key)
      return p
    }, { replace: true })
  }

  return (
    <>
      <Choices label="הצבעה" value={vote} onChange={(v) => filter('vote', v)}
        options={[...RESULTS, NONE].map((k) => ({ value: k, label: LABEL[k], count: member.votes.filter((v) => kind(v) === k).length })).filter((o) => o.count > 0)} />
      {topics.length > 0 && <Choices label="נושא, בחוקים שניתחנו" value={topic} onChange={(v) => filter('topic', v)} options={topics} />}
      <p role="status" className="mt-8 text-lg font-semibold">{countLaws(found.length)}</p>
      <List votes={found.slice(0, shown)} />
      {found.length > shown && (
        <button className="btn-quiet mt-6 w-full" onClick={() => {
          writePlace(entry, { shown: shown + PAGE })
          setShown(shown + PAGE)
        }}>עוד {countLaws(Math.min(PAGE, found.length - shown))}</button>
      )}
    </>
  )
}

function List({ votes }: { votes: LawVoteItem[] }) {
  const laws = useLaws()
  const byId = new Map(laws.data?.map((l) => [l.id, l]))
  return (
    <ul className="mt-3 divide-y divide-line border-t-2 border-ink">
      {votes.map((v) => {
        const { subject, details } = splitTitle(v.title)
        const law = byId.get(v.law_id)
        return (
          <li key={v.law_id} className="grid gap-x-8 gap-y-1 py-4 sm:grid-cols-[minmax(0,1fr)_11rem]">
            <div>
              {law && <EndedLabel law={law} />}
              <h3 className="font-semibold">
                <Link to={`/laws/${v.law_id}`} className="inline-block py-0.5 decoration-gold decoration-[3px] underline-offset-4 hover:underline">{subject}</Link>
              </h3>
              <LawTags law={{ id: v.law_id, title: v.title, domains: law?.domains ?? [], our_topics: law?.our_topics, tags: law?.tags ?? [] }} className="my-1.5" />
              <p className="text-sm text-ink-soft">{[formatDate(v.date), details].filter(Boolean).join(' · ')}</p>
            </div>
            <p className={v.result ? 'font-semibold' : 'text-ink-soft'}>{LABEL[kind(v)]}</p>
          </li>
        )
      })}
    </ul>
  )
}

function Factions({ factions }: { factions: FactionPeriod[] }) {
  return (
    <ul className="mt-1 space-y-3">
      {partiesOf(factions).map((party) => (
        <li key={party.name}>
          <PartyLabel name={party.name} />
          {/* A line for each Knesset: its new faction ids are not a member switching. */}
          <ul>{party.periods.map((f) => (
            <li key={`${f.id} ${f.start}`}>הכנסת ה־{f.term}: {f.name !== party.name && `${f.name}, `}{dates(f)}</li>
          ))}</ul>
        </li>
      ))}
    </ul>
  )
}

/**
 * As they are in the data, the last one first. Which names of the past are one party we don't know, so
 * none gets a label of its own: a new name must not look like a member who switched.
 */
function OlderFactions({ factions }: { factions: FactionPeriod[] }) {
  return (
    <>
      <ul className="mt-1">
        {[...factions].reverse().map((f) => <li key={`${f.id} ${f.start}`} className="py-0.5">הכנסת ה־{f.term}: <span className="font-medium">{f.name}</span>, {dates(f)}</li>)}
      </ul>
      {new Set(factions.map((f) => f.name)).size > 1 && <p className="mt-1 text-sm">השמות הם של אותו זמן. שם חדש לא אומר בהכרח מעבר לסיעה אחרת.</p>}
    </>
  )
}
