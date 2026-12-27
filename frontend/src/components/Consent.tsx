import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { ConsentText } from '../lib/types'

/** The choice to keep the answers in the account. Never made in advance, and next to what it means. */
export function Consent({ text, checked, onChange, changed }: {
  text: ConsentText
  checked: boolean
  onChange: (yes: boolean) => void
  /** They agreed to an earlier text. */
  changed: boolean
}) {
  return (
    <div>
      {changed && <p className="mb-3 font-medium">פרטי השמירה השתנו מאז שהסכמת. כדי להמשיך לשמור בחשבון צריך לקרוא ולאשר שוב.</p>}
      <label className="flex items-start gap-3">
        <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-ink" checked={checked} aria-describedby="consent-notice"
          onChange={(e) => onChange(e.target.checked)} />
        <span className="font-medium">{text.statement}</span>
      </label>
      <Notice id="consent-notice" lines={text.notice} />
    </div>
  )
}

export function Notice({ id, lines }: { id?: string; lines: string[] }) {
  return <ul id={id} className="mt-3 list-disc space-y-1.5 ps-5 text-sm text-ink-soft">{lines.map((line) => <li key={line}>{line}</li>)}</ul>
}

/** The text as the server has it now. undefined: loading. null: it couldn't be loaded. */
export function useConsentText(wanted: boolean) {
  const [text, setText] = useState<ConsentText | null>()
  const load = () => api.get<ConsentText>('/api/profile/consent').then(setText, () => setText(null))
  useEffect(() => { if (wanted) void load() }, [wanted])
  return { text, load }
}
