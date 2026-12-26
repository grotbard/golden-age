// The API sends UTC; laws are published on an Israeli calendar day.
const TIME_ZONE = 'Asia/Jerusalem'
export const formatMonth = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString('he-IL', { month: 'long', year: 'numeric', timeZone: TIME_ZONE })
    : 'ללא תאריך'
export const formatDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString('he-IL', { dateStyle: 'medium', timeZone: TIME_ZONE }) : ''
/** For "only …": the counted laws, as the object of a sentence. */
export const theLaws = (n: number) => (n === 1 ? 'את החוק היחיד' : `את ${n.toLocaleString('he-IL')} החוקים`)
export const countLaws = (n: number) => (n === 1 ? 'חוק אחד' : `${n.toLocaleString('he-IL')} חוקים`)
