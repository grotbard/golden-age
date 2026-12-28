import { Link } from 'react-router'
import { FIRST_COVERED_TERM } from '../lib/covered'
import { formatDate } from '../lib/format'
import type { Holder, Legislator, Role } from '../lib/types'

export const MAY_LEAVE = 'שרים וסגני שרים יכולים להפסיק את חברותם בכנסת ולהמשיך בתפקידם.'
export const NOT_ACTIVITY = 'חברות בוועדה לא מעידה על נוכחות או פעילות בה.'
const dates = (role: Role | Holder) => period(role) + (role.at_the_latest ? ' לכל המאוחר' : '')
const period = ({ start, end, maybe_earlier }: Role | Holder) =>
  maybe_earlier ? `מתחילת הכנסת ה־${FIRST_COVERED_TERM} או לפני כן${end ? `, עד ${formatDate(end)}` : ''}`
    : !end ? `מ־${formatDate(start)}` : end === start ? formatDate(start) : `${formatDate(start)} עד ${formatDate(end)}`

/** Where the roles are from, and when they were last compared. */
export function RolesSource({ checkedOn, past = false }: { checkedOn: string | null; past?: boolean }) {
  return (
    <p className="mt-4 text-sm text-ink-soft">
      לפי המאגר הפתוח של הכנסת{!past && `, מהכנסת ה־${FIRST_COVERED_TERM} ואילך`}.{checkedOn && ` נבדק ב־${formatDate(checkedOn)}.`}{' '}
      ייתכנו טעויות בתפקידים ובתאריכים שבמאגר. תיקנו כמה מהן: <Link to="/method#corrections" className="link inline-block py-1">רשימת התיקונים</Link>
    </p>
  )
}

function Line({ role }: { role: Role }) {
  const { title, committee, ministry, faction } = role
  return (
    <li className="py-3">
      <p className={role.end ? '' : 'font-semibold'}>
        {title}
        {committee && <>, {committee.id === null ? committee.name : <Link to={`/committees/${committee.id}`} className="link">{committee.name}</Link>}</>}
        {committee?.parent && <span className="font-normal"> (ועדת משנה של {committee.parent})</span>}
        {ministry && <> · {ministry.id === null ? ministry.name : <Link to={`/ministries/${ministry.id}`} className="link">{ministry.name}</Link>}</>}
        {faction && `, ${faction}`}
      </p>
      <p className="text-sm text-ink-soft">{dates(role)}</p>
    </li>
  )
}
const Lines = ({ roles }: { roles: Role[] }) => (
  <ul className="divide-y divide-line">{roles.map((r, i) => <Line key={i} role={r} />)}</ul>
)

/** What someone did, by government and by Knesset, the latest first. The server joins and orders the roles. */
export function RoleHistory({ member }: { member: Legislator }) {
  const { roles, checked_on, older_checked_on } = member
  if (!checked_on && roles.length === 0) {
    return <section><h2 className="text-heading">תפקידים</h2><p className="mt-3 text-lg">התפקידים עוד לא נטענו.</p></section>
  }
  if (!member.covered) {
    return (
      <section>
        <h2 className="text-heading">תפקידים</h2>
        {roles.length === 0 && <p className="mt-3 text-lg">לא רשומים במאגר תפקידים נוספים על החברות בכנסת.</p>}
        <Groups roles={roles} />
        <RolesSource checkedOn={older_checked_on} past />
      </section>
    )
  }
  const [now, before] = [roles.filter((r) => !r.older), roles.filter((r) => r.older)]
  return (
    <section>
      <h2 className="text-heading">תפקידים</h2>
      {now.length === 0 && <p className="mt-3 text-lg">לא רשומים במאגר תפקידים נוספים על החברות בכנסת{before.length > 0 && ` מאז תחילת הכנסת ה־${FIRST_COVERED_TERM}`}.</p>}
      <Groups roles={now} />
      {now.length > 0 && <p className="mt-4 text-sm text-ink-soft">תפקידים שנמשכו אל תוך הכנסת ה־{FIRST_COVERED_TERM} או התחילו אחריה.</p>}
      <RolesSource checkedOn={checked_on} />
      {before.length > 0 && (
        <details className="mt-6 border-y border-line py-3">
          <summary className="min-h-11 cursor-pointer content-center text-lg font-semibold">תפקידים לפני הכנסת ה־{FIRST_COVERED_TERM} ({before.length})</summary>
          <Groups roles={before} />
          <p className="mt-4 text-sm text-ink-soft">
            לפי המאגר הפתוח של הכנסת.{older_checked_on && ` נבדק ב־${formatDate(older_checked_on)}.`}
          </p>
        </details>
      )}
    </section>
  )
}

/** By government and by Knesset, the latest first. */
function Groups({ roles }: { roles: Role[] }) {
  const title = (r: Role) => (r.government === 0 ? 'הממשלה הזמנית' : r.government !== null ? `הממשלה ה־${r.government}` : `הכנסת ה־${r.term}`)
  const latest = (rows: Role[]) => rows.reduce((day, r) => (r.start > day ? r.start : day), '')
  const groups = [...new Set(roles.map(title))].map((name) => ({ name, rows: roles.filter((r) => title(r) === name) }))
    .sort((a, b) => latest(b.rows).localeCompare(latest(a.rows)))
  return (
    <>
      {groups.map(({ name, rows }) => {
        // Being on a committee is the most common role and says the least, so it is folded.
        const [plain, others] = [rows.filter(isMembership), rows.filter((r) => !isMembership(r))]
        return (
          <section key={name} className="mt-5 border-t-2 border-ink pt-3">
            <h3 className="text-lg font-semibold">{name}</h3>
            {others.length > 0 && <Lines roles={others} />}
            {plain.length > 0 && (
              <details className="border-t border-line py-3">
                <summary className="min-h-11 cursor-pointer content-center font-medium">חברות בוועדות ({plain.length})</summary>
                <Lines roles={plain} />
              </details>
            )}
          </section>
        )
      })}
      {roles.some((r) => r.committee) && <p className="mt-4 text-sm text-ink-soft">{NOT_ACTIVITY}</p>}
    </>
  )
}
const isMembership = (r: Role) => r.committee !== null && r.kind !== 'committee_chair'

/** Everyone who held a role in a committee or a ministry. */
export function Holders({ holders }: { holders: Holder[] }) {
  const parts: [string, Holder[]][] = [['כעת', holders.filter((h) => !h.end)], ['בעבר', holders.filter((h) => h.end)]]
  return (
    <>
      {parts.map(([name, rows]) => rows.length > 0 && (
        <section key={name} className="pt-8">
          <h2 className="text-heading">{name}</h2>
          <ul className="mt-3 divide-y divide-line border-t-2 border-ink">
            {rows.map((h, i) => (
              <li key={i} className="grid gap-x-8 py-3 sm:grid-cols-2">
                <div>
                  {/* Whoever was never a member of the Knesset has no page. */}
                  <p className="text-lg font-semibold">{h.is_member ? <Link to={`/legislators/${h.person_id}`} className="link">{h.name}</Link> : h.name}</p>
                  <p>{h.title}</p>
                </div>
                <p className="text-ink-soft">{dates(h)}{h.government !== null && ` · הממשלה ה־${h.government}`}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  )
}
