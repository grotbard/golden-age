import type { VerdictKind } from '../lib/verdict'

export const VERDICTS: Record<VerdictKind, { label: string; icon: string; className: string }> = {
  positive: { label: 'חיובי עבורך', icon: '▲', className: 'bg-match-light text-match' },
  negative: { label: 'שלילי עבורך', icon: '▼', className: 'bg-clash-light text-clash' },
  mixed: { label: 'מעורב', icon: '◆', className: 'bg-brand-light text-brand' },
  no_impact: { label: 'ללא השפעה אידאולוגית', icon: '○', className: 'bg-ink/5 text-ink/75' },
  no_view: { label: 'אין לך עמדה בנושא', icon: '○', className: 'bg-ink/5 text-ink/75' },
  not_analyzed: { label: 'טרם נותח', icon: '…', className: 'bg-ink/5 text-ink/75' },
}

export function VerdictBadge({ kind }: { kind: VerdictKind }) {
  const v = VERDICTS[kind]
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ${v.className}`}>
      <span aria-hidden>{v.icon}</span>{v.label}
    </span>
  )
}
