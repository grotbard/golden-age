import { countLaws } from '../lib/format'

/** One tap filters, a second one on the same choice removes the filter. */
export function Choices({ label, value, options, onChange }: {
  label: string
  value: string
  options: { value: string; label: string; count: number }[]
  onChange: (value: string) => void
}) {
  return (
    <div role="group" aria-label={label} className="mt-5">
      <p aria-hidden className="font-medium">{label}</p>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {options.map((o) => (
          <button key={o.value} type="button" className="pill" aria-pressed={value === o.value}
            onClick={() => onChange(value === o.value ? '' : o.value)}>
            {value === o.value && <span aria-hidden>✓</span>}
            {o.label} <span aria-label={countLaws(o.count)}>{o.count}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
