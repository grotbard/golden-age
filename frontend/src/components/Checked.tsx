import { FIRST_COVERED_TERM } from '../lib/covered'
import { formatMoment } from '../lib/format'
import { useChecked } from '../lib/queries'

/** In the footer: how fresh the laws are. Nothing before the first check, or when it can't be loaded. */
export function Checked() {
  const { data } = useChecked()
  if (!data?.at) return null
  const at = formatMoment(data.at)
  return data.stale
    ? <p className="font-medium text-white">החוקים מהכנסת ה־{FIRST_COVERED_TERM} ואילך נבדקו לאחרונה מול המאגר של הכנסת ב־{at}. ייתכן שחסרים חוקים חדשים.</p>
    : <p>החוקים מהכנסת ה־{FIRST_COVERED_TERM} ואילך נבדקו מול המאגר של הכנסת ב־{at}.</p>
}
