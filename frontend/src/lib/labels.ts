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
} satisfies Record<string, Label>
export type Topic = keyof typeof TOPICS
export const TOPIC_KEYS = Object.keys(TOPICS) as Topic[]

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
