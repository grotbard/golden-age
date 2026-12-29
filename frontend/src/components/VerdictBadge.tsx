import type { VerdictKind } from '../lib/verdict'

/** Black and white: blue and red are right and left. */
export const VERDICTS: Record<VerdictKind, { label: string; icon: string; className: string }> = {
  positive: { label: 'מתקרב לעמדות שלך', icon: '▲', className: 'bg-ink text-white' },
  negative: { label: 'מתרחק מהעמדות שלך', icon: '▼', className: '!border-ink bg-white text-ink' },
  mixed: { label: 'מעורב', icon: '◆', className: 'bg-wash text-ink' },
  neutral: { label: 'העמדה שלך באמצע', icon: '○', className: 'bg-wash text-ink' },
  no_view: { label: 'דילגת על הנושא', icon: '○', className: 'bg-wash text-ink' },
  no_impact: { label: 'לא נוגע לנושאי השאלון', icon: '○', className: 'bg-wash text-ink' },
  not_compared: { label: 'לא הושווה: אין תגית כיוון', icon: '○', className: 'bg-wash text-ink' },
  not_analyzed: { label: 'טרם נותח', icon: '○', className: 'bg-wash text-ink' },
}

export function VerdictBadge({ kind }: { kind: VerdictKind }) {
  const v = VERDICTS[kind]
  return (
    <span className={`ground inline-flex shrink-0 items-center gap-1.5 rounded px-2.5 py-1 text-sm font-semibold ${v.className}`}>
      <span aria-hidden>{v.icon}</span>{v.label}
    </span>
  )
}
