import { formatMoment } from '../lib/format'
import { useChecked } from '../lib/queries'

/** In the footer: how fresh the laws are. Nothing before the first check, or when it can't be loaded. */
export function Checked() {
  const { data } = useChecked()
  if (!data?.at) return null
  const at = formatMoment(data.at)
  return data.stale
    ? <p className="font-medium text-white">המידע לא נבדק בהצלחה מאז {at}, ולכן ייתכן שחסרים חוקים חדשים.</p>
    : <p>המידע נבדק מול המאגר של הכנסת ב־{at}.</p>
}
