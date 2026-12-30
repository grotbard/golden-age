import type { Axis } from './types'

/**
 * The one table of every tag and label on the site: its name and its colour, the same on every
 * page. The name is always written beside the colour. No two share a colour (see the test).
 */
export interface Label {
  name: string
  colour: string
}

/** What a law is about. Never a direction, and no part of any result. */
export const TOPICS = {
  finance: { name: 'כספים', colour: '#8E8B0F' },
  commerce: { name: 'מסחר', colour: '#E65909' },
  social: { name: 'רווחה ועבודה', colour: '#A780E6' },
  health: { name: 'בריאות', colour: '#569BC1' },
  education: { name: 'חינוך', colour: '#FB4F84' },
  justice: { name: 'משפט', colour: '#E44FDD' },
  security: { name: 'ביטחון', colour: '#00A57D' },
  interior: { name: 'פנים', colour: '#AE887D' },
  // Ours, from a list kept by hand, and not taken from the Knesset's subjects.
  women: { name: 'נשים ושוויון מגדרי', colour: '#296631' },
} satisfies Record<string, Label>
export type Topic = keyof typeof TOPICS
export const TOPIC_KEYS = Object.keys(TOPICS) as Topic[]
/** The topics that only we give. */
export type OurTopic = 'women'
/** Which laws have our topic, wherever the site says so. The second part is for whoever wants to know more. */
export const OUR_TOPIC_RULE = 'חוקים שעוסקים בנשים, בשוויון בין נשים לגברים, בהיריון, בלידה או בחופשת לידה והורות, חוקים שקובעים כלל שונה לנשים ולגברים או משווים ביניהם, וחוקים שהכינה ועדת הכנסת לקידום מעמד האישה. הופעה ברשימה אינה דעה על החוק, וייתכן שחסרים חוקים.'
export const OUR_TOPIC_MORE = 'חוק נכלל עם תיקוניו אם הוא עצמו עוסק בנושא, או אם הוועדה הכינה לפחות שניים מהם. רוב החוקים על עבירות מין אינם כאן, כי הם חלים על כולם. הבחירה בנושא ובכללים היא שלנו. הרשימה הוכנה ונבדקה בבינה מלאכותית, ואדם עוד לא עבר עליה.'
/** Everything a law is about: the Knesset's subjects, or a person's or AI's, and then ours. */
export const topicsOf = (law: { domains: Topic[]; our_topics?: OurTopic[] }): Topic[] => [...law.domains, ...(law.our_topics ?? [])]

const INK = '#1B1A17'
export const LEFT = { name: 'שמאל', colour: '#C8102E' }
export const RIGHT = { name: 'ימין', colour: '#154DE9' }
/** Whether conscription has a left and a right. backend/app/score.py has the same line, and a test holds the two together. */
const CONSCRIPTION_HAS_SIDES: boolean = false
/**
 * The areas in which left and right say something, by our own definitions: the first pole of the
 * axis (a negative direction) is the left, the second the right. The short names are for tags.
 */
export const AREAS: Record<string, string> = {
  economy: 'כלכלה',
  welfare: 'רווחה ומיסים',
  religion_state: 'דת ומדינה',
  judiciary: 'מערכת המשפט',
  security_liberties: 'ביטחון וחירויות',
  territories: 'יו״ש / הגדה',
  national_identity: 'זהות ומיעוטים',
  social_values: 'משפחה ומגדר',
  environment: 'סביבה',
  ...(CONSCRIPTION_HAS_SIDES ? { conscription: 'גיוס' } : {}),
}
export const SIDED = new Set(Object.keys(AREAS))
export const OUR_SIDES = 'ימין ושמאל כאן הם לפי ההגדרות שלנו לכל תחום, ולא לפי עמדת המפלגות.'

/**
 * Where a law moves things, by the axis of the questionnaire: toward its first pole or its second.
 * White text on the full colour. From the analysis only. These are the labels of single areas, on a law's own page. The law as a
 * whole has one label, from the server: see lib/score.ts.
 */
export const DIRECTIONS: Record<string, readonly [Label, Label]> = {
  ...Object.fromEntries(Object.entries(AREAS).map(([axis, area]) =>
    [axis, [{ ...LEFT, name: `${area}: ${LEFT.name}` }, { ...RIGHT, name: `${area}: ${RIGHT.name}` }] as const])),
  // Never left or right.
  ...(CONSCRIPTION_HAS_SIDES ? {} : { conscription: [{ name: 'שוויון בגיוס', colour: '#B65577' }, { name: 'הסדר מיוחד ללומדי תורה', colour: '#6F046C' }] as const }),
}

/** The colours of a score: full where a law moves policy clearly, and light, with a full border, where in a limited way. */
export interface Tone {
  ground: string
  text: string
  border: string
}
export const LIGHT = 0.45
export function toneOf(score: number): Tone {
  if (!score) return { ground: '#DCDAD5', text: INK, border: '#56534C' }
  const { colour } = score < 0 ? LEFT : RIGHT
  return Math.abs(score) === 1 ? { ground: colour, text: '#FFFFFF', border: colour } : { ground: tint(colour, LIGHT), text: INK, border: colour }
}

/** The directions of a law that have a tag, the strongest first. */
export function directionsOf<T extends { axis: string; direction: number }>(tags: T[]): { tag: T; label: Label }[] {
  return [...tags].sort((a, b) => Math.abs(b.direction) - Math.abs(a.direction))
    .flatMap((tag) => (DIRECTIONS[tag.axis] && tag.direction ? [{ tag, label: DIRECTIONS[tag.axis][tag.direction < 0 ? 0 : 1] }] : []))
}

/** From 1 to -1: half of the stored direction. Only where there is a left and a right. */
export const scoreOf = ({ axis, direction }: { axis: string; direction: number }) => (SIDED.has(axis) ? direction / 2 : null)
/** A score with its sign. The marks around it keep the sign on its left in Hebrew text. */
export const signed = (score: number) => `\u2066${score > 0 ? '+' : ''}${String(score).replace('-', '−')}\u2069`
/** "ימין, באופן ברור (+1)", or "באופן ברור" where the tag's own name says the direction. */
export function inWords(tag: { axis: string; direction: number }): string {
  const score = scoreOf(tag)
  const how = Math.abs(tag.direction) === 2 ? 'באופן ברור' : 'במידה מוגבלת'
  if (score === null) return how
  return `${(score < 0 ? LEFT : RIGHT).name}, ${how} (${signed(score)})`
}

/** What the tag's name leaves out, in an area without left and right. Null when the end of the scale is called just that. */
export function poleOf(tag: { axis: string; direction: number }, axis: Axis | undefined): string | null {
  const pole = tag.direction > 0 ? axis?.positive_pole : axis?.negative_pole
  return pole && !SIDED.has(tag.axis) && pole !== DIRECTIONS[tag.axis]?.[tag.direction < 0 ? 0 : 1].name ? pole : null
}

/** What we call left or right in an area. A definition: it says nothing about the law beside it. */
export function sideMeans(axis: Axis | undefined, direction: number): string | null {
  if (!axis || !SIDED.has(axis.key)) return null
  return `מה זה ${(direction < 0 ? LEFT : RIGHT).name} בתחום הזה: ${direction < 0 ? axis.negative_pole : axis.positive_pole}`
}

/** What became of a law. White text on the full colour. */
export const ENDINGS = {
  repealed: { name: 'החוק בוטל', colour: '#1B1A17' },
  void: { name: 'נפסל בבג״ץ', colour: '#6B0F0F' },
  past_date: { name: 'עבר התאריך שנקבע', colour: '#56606E' },
} satisfies Record<string, Label>
export type Ending = keyof typeof ENDINGS

/** What the Knesset's own list says became of an older law. Outlined, since we didn't check it. */
export const OFFICIAL = {
  valid: { name: 'תקף', colour: '#5588FF' },
  repealed: { name: 'בטל', colour: '#993355' },
  expired: { name: 'פקע', colour: '#BB7722' },
  outdated: { name: 'נושן', colour: '#776611' },
} satisfies Record<string, Label>

/** The site's gold. A Basic Law and an amendment to one are the same kind of label. */
export const BASIC_LAW = '#E2B13C'

/** A colour mixed with white, for the ground behind dark text. */
export function tint(colour: string, share: number): string {
  const part = (at: number) => Math.round(255 - (255 - parseInt(colour.slice(at, at + 2), 16)) * share)
  return `#${[1, 3, 5].map((at) => part(at).toString(16).padStart(2, '0')).join('')}`.toUpperCase()
}
/** How strong the ground of a topic's tag is, and of one that is chosen in the filter. */
export const GROUND = 0.26
export const CHOSEN = 0.5
