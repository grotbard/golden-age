import { Fragment, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import { LoadError, NOT_REVIEWED } from '../components/Notes'
import { NOT_ACTIVITY } from '../components/Roles'
import { FIRST_COVERED_TERM } from '../lib/covered'
import { OUR_SIDES, OUR_TOPIC_MORE, OUR_TOPIC_RULE, SIDED, signed, toneOf, TOPICS } from '../lib/labels'
import { formatDate } from '../lib/format'
import { useAxes, useCorrectedRoles, useCoverage } from '../lib/queries'
import type { CorrectedName } from '../lib/types'
import { SCORES, TIE } from '../lib/score'
import { useTitle } from '../lib/useTitle'
import { THRESHOLD } from '../lib/verdict'
import { WHY_NOT_RECORDED } from '../lib/votes'

/** What else counts in an area, beside its two definitions. Only on this page: not part of the prompt. */
const ALSO: Record<string, string | undefined> = {
  security_liberties: 'גם שינוי בעונשים נחשב כאן, אם הוא נוגע לענישה או להחזקה במעצר ובמאסר באופן כללי, או לעבירות ביטחון וטרור: החמרה היא ימין, הקלה היא שמאל.',
}

const SCORE_MEANS: Record<(typeof SCORES)[number], string> = {
  [-1]: 'החוק מזיז את המדיניות שמאלה, באופן ברור',
  [-0.5]: 'החוק מזיז אותה שמאלה, במידה מוגבלת או בעקיפין',
  0: 'ניתחנו את החוק ולא מצאנו כיוון באף אחד מנושאי השאלון',
  0.5: 'החוק מזיז אותה ימינה, במידה מוגבלת או בעקיפין',
  1: 'החוק מזיז את המדיניות ימינה, באופן ברור',
}

export function MethodPage() {
  useTitle('איך זה עובד')
  const axes = useAxes()
  return (
    <div className="wrap py-10">
      <h1 className="text-title">איך זה עובד</h1>
      <p className="mt-3 max-w-2xl text-lg">מהמאגר של הכנסת, דרך ניתוח עם ציטוט, להשוואה שנעשית בדפדפן שלך.</p>
      <div className="mt-8 divide-y divide-line border-t-2 border-ink">
        <Part title="מאיפה המידע">
          <p>רשימת החוקים, התקצירים הרשמיים והמסמכים מגיעים מהמאגר הפתוח של הכנסת. האתר כולל כרגע חוקים שהתקבלו בקריאה שלישית, ועדיין לא החלטות ממשלה.</p>
          <Coverage />
        </Part>
        <Part title="התגיות הצבעוניות">
          <p>התגיות אומרות באיזה תחום החוק עוסק. הכנסת מסווגת כל חוק לפי נושאים, וחוק באתר מקבל את הנושאים של החוק שהוא קובע או מתקן ישירות. נושאים של חוק שהשתנה רק בעקיפין לא נכללים.</p>
          <p>את נושאי הכנסת קיבצנו לשמונה תחומים. הקיבוץ הוא שלנו, לא של הכנסת. נושאים שלא מתאימים לאף תחום, למשל דתות, בחירות ותחבורה, לא מקבלים תגית. גם חוק ששייך ליותר משלושה תחומים, כמו תוכנית כלכלית, מוצג בלי תגית.</p>
          <p>התחום התשיעי, „{TOPICS.women.name}”, לא נקבע לפי נושאי הכנסת אלא לפי כלל שלנו: {OUR_TOPIC_RULE} {OUR_TOPIC_MORE} הוא מוצג גם בחוק ששייך ליותר משלושה תחומים.</p>
          <p>תגיות התחום לא אומרות לאן החוק מושך, ולא משפיעות על ההשוואה לעמדות שלך.</p>
          <p>התגית הגדולה, „ימין” או „שמאל” עם ציון, היא של החוק כולו. היא מופיעה רק בחוקים שניתחנו, ולחיצה עליה פותחת את ההסבר, הציטוט וההגדרה בכל תחום. בדף החוק יש גם תגית לכל תחום, למשל „כלכלה: ימין”. עוד על כך ב„<a className="link" href="#score">מה התגית והציון של חוק אומרים</a>”.</p>
        </Part>
        <Part title="חוקי יסוד">
          <p>התווית „חוק יסוד” נקבעת לפי השם הרשמי בלבד: השם צריך להתחיל במילים „חוק־יסוד”. אם מופיעה בשם גם המילה „תיקון”, כתוב „תיקון לחוק יסוד”. חוק שרק מזכיר חוק יסוד בשמו לא מקבל תווית.</p>
          <p>התווית לא משפיעה על ההשוואה לעמדות שלך.</p>
        </Part>
        <Part title="חוקים ששונו או בוטלו">
          <p>כל חוק מוצג כפי שהתקבל. אנחנו לא עוקבים אחרי כל שינוי, ביטול או פקיעה מאוחרים. לכן גם חוק בלי הודעת ביטול אולי תוקן, בוטל או פקע מאז.</p>
          <p>כשאנחנו יודעים שחוק בוטל, „החוק בוטל” מופיע לפני כל דבר אחר, עם קישור לחוק שביטל אותו. שם של חוק לבדו לא מספיק: צריך לקרוא את הנוסח שפורסם. אם רק בינה מלאכותית קראה אותו, זה כתוב בהודעה.</p>
          <p>כשבג״ץ הורה על בטלות של חוק שלם, גם זה כתוב לפני כל דבר אחר, עם קישור לפסק הדין. במאגר של הכנסת אין פסקי דין, ולכן אנחנו מוסיפים אותם ידנית, והרשימה אולי לא מלאה.</p>
        </Part>
        <Part title="חוקים לזמן מוגבל">
          <p>יש חוקים שהתקבלו מראש לתקופה קצובה. כשהתקציר הרשמי נוקב בתאריך, אנחנו מציגים אותו לפני כל דבר אחר. אחרי התאריך כתוב שתוקף החוק היה עד אז, ושייתכן שהוארך. אם מצאנו חוק מאוחר יותר שהאריך את ההסדר, הפך אותו לקבוע או החליף אותו בהסדר חדש, יש קישור. אם התקציר של חוק מאוחר לא מזכיר את ההסדר הקודם, ייתכן שלא קישרנו ביניהם.</p>
          <p>כל תאריך מגיע עם ציטוט מהתקציר, ובדיקה אוטומטית מוודאת שהציטוט והתאריך באמת כתובים בו. אם התאריך נלקח מנוסח החוק שפורסם, זה כתוב, עם קישור לנוסח. כל עוד אדם לא אישר את התאריך, גם זה כתוב לידו.</p>
          <p>המידע הזה חלקי. אם התקציר קובע רק משך זמן או אירוע, אנחנו לא מחשבים תאריך, אלא כותבים שהחוק נקבע לזמן מוגבל ומצטטים את התקציר. חוק כזה לא נספר עם החוקים שעבר התאריך שנקבע להם, וגם לא חוק שההסדר שלו הפך לקבוע. יש גם חוקים בלי תקציר. לכן חוק יכול להסתיים בלי שנדע.</p>
          <p>בתוצאות שלך, חוקים שנפסלו בבג״ץ, חוקים שבוטלו וחוקים שעבר התאריך שנקבע להם נספרים בנפרד. חוק ששייך ליותר מקבוצה אחת נספר רק בראשונה מהן, לפי הסדר הזה.</p>
          <p>חוק שהוארך כמה פעמים, או שהפך לקבוע, נספר פעם אחת: לפי החוק המאוחר ביותר שניתחנו ושמצאנו לו כיוון באחד מנושאי השאלון. שאר החוקים בשרשרת מופיעים בקבוצה נפרדת. למשל: בכנסת ה־25 הסדר השיטור העירוני הוארך תשע פעמים והפך לקבוע, ונספר כחוק אחד. אם רק חלק מחוק קודם היה זמני, הוא נספר בנפרד, כי שאר החוק עומד בפני עצמו. הסדר חדש שבא אחרי הסדר שהסתיים נספר כחוק נוסף.</p>
        </Part>
        <Part title="איך מנתחים חוק">
          <p>מודל בינה מלאכותית קורא את התקציר הרשמי ומסמן באילו נושאים החוק משנה את המצב, לאיזה כיוון ובאיזו עוצמה. המודל לא מקבל שום מידע עליך.</p>
          <p>כל סימון חייב לכלול ציטוט. אם הציטוט לא מופיע בתקציר, הסימון נפסל, ובדף החוק כתוב שהניתוח חלקי.</p>
          <p>הבדיקה הזאת מוודאת שהציטוט אמיתי, לא שהמודל הבין אותו נכון. {NOT_REVIEWED} לכן המקור מוצג תמיד.</p>
        </Part>
        <Part title="איך משווים לעמדות שלך">
          <p>בכל נושא מכפילים את כיוון החוק (בין <N>−2</N> ל־<N>2</N>) בעמדה שלך (בין <N>−2</N> ל־<N>2</N>) ובחשיבות (1, או 2 לנושא שחשוב לך במיוחד). מחברים את הנושאים ומחלקים בסכום הגבוה ביותר האפשרי, כך שהתוצאה היא בין <N>−1</N> ל־<N>1</N>.</p>
          <ul className="list-disc space-y-1 ps-5">
            <li>תוצאה של <N>{THRESHOLD}</N> ומעלה: החוק מתקרב לעמדות שלך.</li>
            <li>תוצאה של <N>−{THRESHOLD}</N> ומטה: החוק מתרחק מהעמדות שלך.</li>
            <li>ביניהן: מעורב. נושאים שונים בחוק מושכים לכיוונים מנוגדים.</li>
          </ul>
          <p>נושא שדילגת עליו, או שהעמדה שלך בו באמצע, לא נכנס לחישוב.</p>
          <p>„מתקרב” לא אומר שהחוק טוב או רע, או שהוא משתלם לך כלכלית.</p>
        </Part>
        <Part title="איך הצביעו חברי הכנסת">
          <p>אנחנו מציגים רק את ההצבעה בקריאה השלישית, כפי שהכנסת פרסמה אותה. אם אין הצבעה כזאת במאגר, או שהיא נערכה בהרמת ידיים, זה מה שכתוב בדף.</p>
          <p>{WHY_NOT_RECORDED}</p>
          <p>אלה ספירות בלבד. אנחנו לא מדרגים חברי כנסת, לא נותנים להם ציון ולא משווים אותם לעמדות שלך.</p>
        </Part>
        <Part title="תפקידים בכנסת ובממשלה">
          <p>התפקידים והתאריכים מגיעים מהמאגר של הכנסת. ייתכנו בו טעויות. תיקנו שגיאות כתיב בכמה תארים, ותארים, תאריכים או משרדים שגויים בכמה תפקידים. כל תיקון רשום אצלנו עם המקור שלו. שורות רצופות של אותו תפקיד מוצגות כתקופה אחת. חברות בוועדה לא מוצגת בזמן שאותו אדם עמד בראשה.</p>
          <p>תפקידים מלפני הכנסת ה־{FIRST_COVERED_TERM} מוצגים רק בדפים של חברי הכנסת. אין דפים לוועדות של אז, ובדפי המשרדים מופיעים רק בעלי תפקידים מהכנסת ה־{FIRST_COVERED_TERM} ואילך.</p>
          <p>מי שממלא מקום של שר מוצג כממלא מקום, לא כשר. „ממלא מקום ראש הממשלה” הוא תואר של שר שנקבע מראש להחליף את ראש הממשלה כשהוא בחו״ל או כשנבצר ממנו זמנית למלא את תפקידו.</p>
          <p>בכל ממשלה המאגר נותן למשרד מספר חדש, ולפעמים גם שם חדש. חיברנו משרדים שנראים לנו כהמשך של אותו משרד לפי רשימה שערכנו ידנית. חלק מהחיבורים נבדקו מול החלטות ממשלה, בעזרת בינה מלאכותית. את החיבורים לשמות החדשים מדצמבר 2026 ואת חלק מהשמות הישנים עוד לא בדקנו.</p>
          <p>שני תפקידים שהמאגר ממשיך לרשום אחרי שהמשרד נסגר מוצגים רק עד יום הסגירה. ייתכן שחסרים תפקידים שהמאגר לא רושם, למשל מילוי מקום קצר.</p>
          <p>לפי סעיף 24(ג) לחוק־יסוד: הממשלה, מילוי מקום של שר שחדל לכהן מוגבל לשלושה חודשים. בחלק מהתפקידים של ממלאי מקום תיקנו את התאריך או את התואר לפי החלטות הממשלה ועמודי הממשלות באתר משרד ראש הממשלה. כשחישבנו את המועד האחרון בעצמנו, כתוב לידו „לכל המאוחר”.</p>
          <p>שר או סגן שר שהוא חבר הכנסת רשאי להפסיק את חברותו בכנסת ולהמשיך בתפקידו, חוץ מראש הממשלה וממלא מקומו. אם יחדל לכהן בתפקיד, חברותו באותה כנסת תתחדש. שר, חוץ מראש הממשלה וממלא מקומו, יכול גם לא להיות חבר הכנסת כלל.</p>
          <p>{NOT_ACTIVITY}</p>
          <Corrections />
        </Part>
        <Part title="מה קורה לעמדות שלך">
          <p>ההשוואה והסינון נעשים בדפדפן. האתר תמיד טוען את כל הרשימה, כך שאי אפשר ללמוד ממנה מה סיננת. בלי חשבון, העמדות נשמרות רק בדפדפן הזה. בחשבון הן נשמרות רק אם אישרת, ואפשר למחוק אותן בכל רגע.</p>
        </Part>
        <Part title="מה התגית והציון של חוק אומרים" id="score">
          <ul className="space-y-1">
            {SCORES.map((one) => {
              const { ground, text, border } = toneOf(one)
              return (
                <li key={one} className="flex items-start gap-3">
                  <strong className="ground w-14 shrink-0 rounded-full border-2 text-center" style={{ backgroundColor: ground, color: text, borderColor: border }}>{signed(one)}</strong>
                  <span className="pt-0.5">{SCORE_MEANS[one]}</span>
                </li>
              )
            })}
          </ul>
          <p>התגית „ימין” או „שמאל” היא שלנו, לפי ההגדרות שלנו לכל תחום. בינה מלאכותית נותנת את הציונים לפי התקציר הרשמי של החוק. {NOT_REVIEWED}</p>
          <p>צבע חזק אומר שהחוק מזיז את המדיניות לצד הזה באופן ברור, וצבע בהיר אומר שבמידה מוגבלת או בעקיפין. הצבע והציון לא אומרים אם החוק טוב, חשוב או קיצוני, ולא מתארים את מי שהצביעו עליו. הם זהים לכל מי שנכנס לאתר.</p>
          <p>הציון של החוק הוא של התחום שבו הכיוון הכי ברור. אם הוא מושך בתחומים שונים לצדדים שונים, הצד הברור יותר נותן את התגית, ודף החוק אומר איפה הוא מושך לצד השני. רק כששני הצדדים ברורים באותה מידה כתוב „{TIE}”, בלי ציון.</p>
          <p>לכמה מקרים יש כלל מיוחד. חוק שרק מאריך הסדר זמני או מסיים אותו מוקדם, וחוק שרק מעלה או מוריד מס או תשלום חובה אחר, מקבלים צבע בהיר גם כשהכיוון ברור. שינוי בעונש על עבירה רגילה אחת לא נחשב לכיוון בתחום „ביטחון וחירויות”. חוק שרק מנציח אדם, קהילה או אירוע לא מקבל כיוון. הכללים האלה נוספו או חודדו עם הזמן, ולכן חוק שניתחנו קודם אולי סומן אחרת.</p>
          <p>0 ניתן רק לחוק שניתחנו ושלא מצאנו לו כיוון. לחוק שעוד לא ניתחנו, או שאין לו תקציר רשמי, אין ציון.</p>
          <p>ההגדרות נמצאות ב„<a className="link" href="#sides">ימין ושמאל בכל תחום</a>”.</p>
        </Part>
        <Part title="ימין ושמאל בכל תחום" id="sides">
          <p>{OUR_SIDES} אף צד אינו „הנכון”.</p>
          <p>בכל תחום שהחוק משנה יש לו ציון נפרד. בתחום שאין בו כיוון אין תגית. גם חוקים ישנים מסומנים לפי ההגדרות של היום.</p>
          {axes.isError && <LoadError text="לא הצלחנו לטעון את ההגדרות." onRetry={() => axes.refetch()} />}
          {axes.data && (
            <table className="w-full table-fixed border-collapse text-start">
              <thead>
                <tr className="border-b-2 border-ink">
                  <th scope="col" className="w-[28%] py-2 text-start font-semibold">תחום</th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">ימין</th>
                  <th scope="col" className="py-2 text-start font-semibold">שמאל</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {axes.data.filter((a) => SIDED.has(a.key)).map((a) => (
                  <Fragment key={a.key}>
                    <tr className="align-top">
                      <th scope="row" rowSpan={ALSO[a.key] ? 2 : 1} className="py-3 text-start font-semibold">{a.name}</th>
                      <td className="px-3 py-3">{a.positive_pole}</td>
                      <td className="py-3">{a.negative_pole}</td>
                    </tr>
                    {ALSO[a.key] && <tr className="!border-t-0"><td colSpan={2} className="px-3 pb-3">{ALSO[a.key]}</td></tr>}
                  </Fragment>
                ))}
              </tbody>
            </table>
          )}
          {axes.data?.filter((a) => !SIDED.has(a.key)).map((a) => (
            <p key={a.key}>„{a.name}” הוא נושא שאנחנו לא מסמנים בו ימין או שמאל. התגיות שלו אומרות רק מה החוק עושה: {a.negative_pole}, או {a.positive_pole}.</p>
          ))}
        </Part>
      </div>
    </div>
  )
}

/** What older laws lack. The numbers are from the data. */
function Coverage() {
  const { data } = useCoverage()
  return (
    <>
      <p>שמות החוקים, התאריכים, התקצירים והמסמכים הם מכל הכנסות שיש באתר. הצבעות, ביטולים, תאריכי סיום וניתוחים הם רק מהכנסת ה־{FIRST_COVERED_TERM} ואילך. בחוקים ישנים יותר לא בדקנו אם הם שונו, בוטלו או הסתיימו מאז, ולכן הם לא נספרים בתוצאות שלך. חוקים מהכנסות הקודמות נבדקים מול המאגר בנפרד, ולעתים רחוקות יותר.</p>
      {data && data.without_summary > 0 && (
        <p>
          ל־{data.without_summary.toLocaleString('he-IL')} מתוך {data.laws.toLocaleString('he-IL')} החוקים באתר אין תקציר רשמי.
          {data.summaries_since_term && ` לרוב החוקים יש תקציר רק החל מהכנסת ה־${data.summaries_since_term}.`}
        </p>
      )}
    </>
  )
}

const N = ({ children }: { children: ReactNode }) => <span dir="ltr">{children}</span>

function Part({ title, id, children }: { title: string; id?: string; children: ReactNode }) {
  return (
    <section id={id} className="grid gap-x-10 gap-y-3 py-8 md:grid-cols-[14rem_minmax(0,1fr)]">
      <h2 className="text-heading">{title}</h2>
      <div className="max-w-2xl space-y-3">{children}</div>
    </section>
  )
}

/** Everything that we show otherwise than the Knesset's data, beside what the data says. */
function Corrections() {
  const { data, isError, refetch } = useCorrectedRoles()
  const linked = useLocation().hash === '#corrections'
  const days = (start: string, end: string | null) => (end === start ? formatDate(start) : `${formatDate(start)} עד ${end ? formatDate(end) : 'היום'}`)
  return (
    <details id="corrections" open={linked} className="border-y border-line py-3">
      <summary className="min-h-11 cursor-pointer content-center font-semibold">מה תיקנו{data && ` (${data.roles.length + data.titles.length + data.ministries.length})`}</summary>
      {isError && <LoadError text="לא הצלחנו לטעון את רשימת התיקונים." onRetry={() => refetch()} />}
      {data && <>
        <p>כך היו השורות במאגר כשבדקנו אותן.</p>
        <h3 className="mt-4 font-semibold">תפקידים ({data.roles.length})</h3>
        <ul className="divide-y divide-line">
          {data.roles.map((c, i) => (
            <li key={i} className="py-3">
              <p className="font-medium">{c.name}</p>
              <p>במאגר: {c.title}, {days(c.start, c.end)}{c.ministry !== null && ` · המשרד: ${c.ministry}`}{c.government !== null && ` · הממשלה ה־${c.government}`}</p>
              <p>באתר: {c.shown ? <>
                {c.shown.title}, {days(c.shown.start, c.shown.end)}{c.shown.at_the_latest && ' לכל המאוחר'}
                {c.shown.ministry !== null && (c.shown.ministry ? ` · המשרד: ${c.shown.ministry}` : ' · בלי שם משרד')}
                {c.shown.government !== null && ` · הממשלה ה־${c.shown.government}`}
              </> : 'לא מוצג'}</p>
              <p className="text-sm text-ink-soft">מקור: {c.source}{c.source_url && <> <a href={c.source_url} target="_blank" rel="noreferrer" className="link inline-block py-1">{c.source_url.startsWith('https://he.wikipedia.org/') ? 'לערך בוויקיפדיה' : 'לעמוד באתר הממשלה'}</a></>}</p>
            </li>
          ))}
        </ul>
        <CorrectedNames title="שגיאות כתיב בתארים" names={data.titles} />
        <CorrectedNames title="שמות של משרדים" names={data.ministries} />
      </>}
    </details>
  )
}

function CorrectedNames({ title, names }: { title: string; names: CorrectedName[] }) {
  return (
    <>
      <h3 className="mt-4 font-semibold">{title} ({names.length})</h3>
      <ul className="divide-y divide-line">
        {names.map((n) => <li key={n.wrong} className="py-2">במאגר: „{n.wrong}”. באתר: „{n.right}”.</li>)}
      </ul>
      {/* One line for each different source. */}
      {[...new Set(names.map((n) => n.source))].map((source) => <p key={source} className="text-sm text-ink-soft">מקור: {source}</p>)}
    </>
  )
}
