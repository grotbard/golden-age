import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { VERDICTS, VerdictBadge } from '../components/VerdictBadge'
import { formatDate, useAxes, useLaws } from '../lib/queries'
import { useSession } from '../lib/session'
import { computeVerdict, type VerdictKind } from '../lib/verdict'

const PAGE = 30

export function LawsPage() {
  const laws = useLaws()
  const axes = useAxes()
  const { positions, loading } = useSession()
  const [search, setSearch] = useState('')
  const [axis, setAxis] = useState('')
  const [kind, setKind] = useState<VerdictKind | ''>('')
  const [shown, setShown] = useState(PAGE)

  // Only topics that some law really touches are offered.
  const topics = useMemo(
    () =>
      (axes.data ?? [])
        .map((a) => ({ ...a, count: (laws.data ?? []).filter((l) => l.tags.some((t) => t.axis === a.key)).length }))
        .filter((a) => a.count > 0),
    [axes.data, laws.data],
  )

  const rows = useMemo(() => {
    const words = search.trim().split(/\s+/).filter(Boolean)
    return (laws.data ?? [])
      .map((law) => ({ law, verdict: computeVerdict(law, positions ?? {}) }))
      .filter(({ law, verdict }) => {
        const text = `${law.title} ${law.plain_summary ?? ''} ${law.committee ?? ''}`
        return (
          words.every((w) => text.includes(w)) &&
          (!axis || law.tags.some((t) => t.axis === axis)) &&
          (!kind || verdict.kind === kind)
        )
      })
  }, [laws.data, positions, search, axis, kind])

  return (
    <>
      <h1 className="text-3xl font-bold">מה הכנסת חוקקה, ומה זה אומר לגביך</h1>
      <p className="mt-2 text-ink/75">החוקים שהתקבלו בכנסת ה־25, מתוך המאגר הרשמי של הכנסת.</p>

      {!loading && !positions && (
        <div className="card mt-6 flex flex-wrap items-center justify-between gap-4 bg-brand-light">
          <p>עונים על עשר שאלות קצרות, ורואים לכל חוק אם הוא חיובי או שלילי לפי העמדות שלך.</p>
          <Link to="/views" className="btn-primary">לשאלון</Link>
        </div>
      )}

      <div className="mt-6 flex flex-wrap gap-3" onChange={() => setShown(PAGE)}>
        <input
          type="search" aria-label="חיפוש חוק" placeholder="חיפוש חוק"
          className="min-w-48 flex-1 rounded-lg border border-line px-3 py-2"
          value={search} onChange={(e) => setSearch(e.target.value)}
        />
        {topics.length > 0 && (
          <select aria-label="נושא" className="rounded-lg border border-line bg-white px-3 py-2"
            value={axis} onChange={(e) => setAxis(e.target.value)}>
            <option value="">כל הנושאים</option>
            {topics.map((a) => <option key={a.key} value={a.key}>{a.name} ({a.count})</option>)}
          </select>
        )}
        {positions && (
          <select aria-label="התאמה" className="rounded-lg border border-line bg-white px-3 py-2"
            value={kind} onChange={(e) => setKind(e.target.value as VerdictKind | '')}>
            <option value="">כל ההתאמות</option>
            {Object.entries(VERDICTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
        )}
      </div>

      {laws.isPending && <p className="mt-8">טוען חוקים…</p>}
      {laws.isError && <p role="alert" className="mt-8 text-clash">לא הצלחנו לטעון את החוקים. כדאי לרענן את הדף.</p>}
      {laws.data && <p className="mt-6 text-sm text-ink/75">{rows.length} חוקים</p>}

      <ul className="mt-2 space-y-3">
        {rows.slice(0, shown).map(({ law, verdict }) => (
          <li key={law.id} className="card">
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
              <h2 className="min-w-0 flex-1 basis-72 text-lg font-bold">
                <Link to={`/laws/${law.id}`} className="hover:underline">{law.title}</Link>
              </h2>
              {(positions || !law.analyzed_at) && <VerdictBadge kind={verdict.kind} />}
            </div>
            {law.plain_summary && <p className="mt-2">{law.plain_summary}</p>}
            <p className="mt-2 text-sm text-ink/75">
              {[formatDate(law.published_at), law.committee,
                ...law.tags.map((t) => axes.data?.find((a) => a.key === t.axis)?.name)]
                .filter(Boolean).join(' · ')}
            </p>
          </li>
        ))}
      </ul>
      {rows.length > shown && (
        <button className="btn-quiet mt-6 w-full" onClick={() => setShown(shown + PAGE)}>עוד חוקים</button>
      )}
    </>
  )
}
