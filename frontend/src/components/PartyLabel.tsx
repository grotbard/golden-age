import { useParties } from '../lib/queries'
import { LogoCredit } from './Photo'

/** The party's logo with its name, or the name alone, as for the parties of the past. White, so that no logo is recoloured, and unlike the labels of directions. */
export function PartyLabel({ name, plain = false }: { name: string; plain?: boolean }) {
  const parties = useParties().data
  const logos = plain ? [] : (parties?.find((p) => p.name === name)?.logos ?? [])
  return (
    <span className="inline-flex min-h-9 max-w-full flex-col items-start justify-center gap-x-2 gap-y-1 rounded border border-line bg-white px-2 py-1 text-ink sm:flex-row sm:items-center">
      {logos.length > 0 && (
        <span className="flex max-w-full items-center gap-2">
          {logos.map((l) => <img key={l.address} src={l.address} alt="" width={l.width} height={l.height} loading="lazy" decoding="async" className="h-6 w-auto max-w-none" />)}
        </span>
      )}
      <span className="font-medium">{name}</span>
    </span>
  )
}

/** Next to any logos of these parties. Nothing where only names are written. */
export function LogoNotes({ names }: { names: string[] }) {
  const shown = (useParties().data ?? []).filter((p) => p.logos.length > 0 && names.includes(p.name))
  if (shown.length === 0) return null
  return (
    <div className="text-sm text-ink-soft">
      <p>הלוגואים שייכים למפלגות, והשימוש בהם כאן הוא לזיהוי בלבד.</p>
      <details>
        <summary className="inline-block min-h-11 cursor-pointer content-center underline underline-offset-4">מאיפה כל לוגו</summary>
        <ul className="space-y-1">{shown.flatMap((p) => p.logos.map((l) => <LogoCredit key={l.address} party={p.name} logo={l} />))}</ul>
        <p className="mt-1">הלוגואים הוקטנו.</p>
      </details>
    </div>
  )
}
