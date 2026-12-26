import type { VerdictKind } from '../lib/verdict'

export const VERDICTS: Record<VerdictKind, { label: string; icon: string; className: string }> = {
  positive: { label: 'מתקרב לעמדות שלך', icon: '▲', className: 'bg-match-light text-match' },
  negative: { label: 'מתרחק מהעמדות שלך', icon: '▼', className: 'bg-clash-light text-clash' },
  mixed: { label: 'מעורב', icon: '◆', className: 'bg-wash text-ink' },
  neutral: { label: 'העמדה שלך באמצע', icon: '○', className: 'bg-wash text-ink' },
  no_view: { label: 'דילגת על הנושא', icon: '○', className: 'bg-wash text-ink' },
  no_impact: { label: 'לא נוגע לנושאי השאלון', icon: '○', className: 'bg-wash text-ink' },
  not_analyzed: { label: 'טרם נותח', icon: '○', className: 'bg-wash text-ink' },
}

export function VerdictBadge({ kind }: { kind: VerdictKind }) {
  const v = VERDICTS[kind]
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 rounded px-2.5 py-1 text-sm font-semibold ${v.className}`}>
      <span aria-hidden>{v.icon}</span>{v.label}
    </span>
  )
}
