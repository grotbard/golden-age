// The API sends UTC; laws are published on an Israeli calendar day.
const TIME_ZONE = 'Asia/Jerusalem'
export const formatMonth = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString('he-IL', { month: 'long', year: 'numeric', timeZone: TIME_ZONE })
    : 'ללא תאריך'
export const formatDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString('he-IL', { dateStyle: 'medium', timeZone: TIME_ZONE }) : ''
/** A day and an hour, in Israel. */
export const formatMoment = (iso: string) =>
  `${formatDate(iso)}, בשעה ${new Date(iso).toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit', timeZone: TIME_ZONE })}`
/** For "only …": the counted laws, as the object of a sentence. */
export const theLaws = (n: number) => (n === 1 ? 'את החוק היחיד' : `את ${n.toLocaleString('he-IL')} החוקים`)
export const countLaws = (n: number) => (n === 1 ? 'חוק אחד' : `${n.toLocaleString('he-IL')} חוקים`)
/** A committee set up for one bill is named after it, which a list row already says. One with its own subject keeps its name. */
export const shortCommittee = (name: string | null) =>
  name && /^(הוועדה המיוחדת .*חוק|הוועדה לדיון בהצעת חוק)/.test(name) ? 'ועדה מיוחדת' : name
