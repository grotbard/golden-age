import { FIRST_COVERED_TERM } from './covered'

// The API sends UTC; laws are published on an Israeli calendar day.
const TIME_ZONE = 'Asia/Jerusalem'
export const formatMonth = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString('he-IL', { month: 'long', year: 'numeric', timeZone: TIME_ZONE })
    : 'עוד בלי תאריך פרסום'
export const formatDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString('he-IL', { dateStyle: 'medium', timeZone: TIME_ZONE }) : ''
/** With the month in full. */
export const formatFullDate = (iso: string) => new Date(iso).toLocaleDateString('he-IL', { dateStyle: 'long', timeZone: TIME_ZONE })
/** A day and an hour, in Israel. */
export const formatMoment = (iso: string) =>
  `${formatDate(iso)}, בשעה ${new Date(iso).toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit', timeZone: TIME_ZONE })}`
/** For "only …": the counted laws, as the object of a sentence. */
export const theLaws = (n: number) => (n === 1 ? 'את החוק היחיד' : `את ${n.toLocaleString('he-IL')} החוקים`)
export const countLaws = (n: number) => (n === 1 ? 'חוק אחד' : `${n.toLocaleString('he-IL')} חוקים`)
/** Of the laws since the first covered Knesset: older ones aren't analysed. */
export const analysedOf = (analysed: number, all: number) =>
  `ניתחנו ${countLaws(analysed)} מתוך ${all.toLocaleString('he-IL')} שהתקבלו מאז הכנסת ה־${FIRST_COVERED_TERM}. בשאר מוצג התקציר הרשמי, אם יש.`
/** A committee set up for one bill is named after it, which a list row already says. One with its own subject keeps its name. */
export const shortCommittee = (name: string | null) =>
  name && /^(הוועדה המיוחדת .*חוק|הוועדה לדיון בהצעת חוק)/.test(name) ? 'ועדה מיוחדת' : name
