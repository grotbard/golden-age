import type { Law } from './types'

/**
 * From this Knesset on we also have votes, repeals, end dates and analyses. Of older
 * laws there are only names, dates, summaries and documents, and nobody has checked what
 * became of them. The server has the same number: backend/app/covered.py.
 */
export const FIRST_COVERED_TERM = 25
/** The day it began. Whoever served before it still has this day as their start in our data. */
export const FIRST_COVERED_DAY = '2022-11-15'

export const isOlder = (law: Pick<Law, 'term'>) => law.term === null || law.term < FIRST_COVERED_TERM

export const OLDER_NOT_CHECKED = 'לא בדקנו אם החוק הזה שונה, בוטל או הסתיים מאז.'
/** Once above a list. */
export const OLDER_IN_LIST = `יש ברשימה חוקים מלפני הכנסת ה־${FIRST_COVERED_TERM}. לא בדקנו אם הם שונו, בוטלו או הסתיימו מאז.`
