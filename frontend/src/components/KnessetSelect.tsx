/** Every Knesset with its number of laws. A menu, since there are too many for buttons. */
export function KnessetSelect({ terms, value, onChange }: { terms: Map<number, number>; value: string; onChange: (value: string) => void }) {
  return (
    <div className="mt-5">
      <label htmlFor="knesset" className="font-medium">כנסת</label>
      <select id="knesset" value={value} onChange={(e) => onChange(e.target.value)}
        className="mt-1.5 block min-h-11 w-full max-w-xs rounded border border-ink/60 bg-white px-3 py-2">
        <option value="">כל הכנסות</option>
        {[...terms].sort(([a], [b]) => b - a).map(([term, count]) => (
          <option key={term} value={term}>{`הכנסת ה־${term} (${count.toLocaleString('he-IL')})`}</option>
        ))}
      </select>
    </div>
  )
}
