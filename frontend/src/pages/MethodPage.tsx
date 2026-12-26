import type { ReactNode } from 'react'
import { LoadError, NOT_REVIEWED } from '../components/Notes'
import { useAxes } from '../lib/queries'
import { useTitle } from '../lib/useTitle'
import { THRESHOLD } from '../lib/verdict'
import { WHY_NOT_RECORDED } from '../lib/votes'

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
        </Part>
        <Part title="חוקים ששונו או בוטלו">
          <p>כל חוק מוצג כפי שהתקבל. אנחנו לא עוקבים אחרי כל שינוי, ביטול או פקיעה מאוחרים. לכן גם חוק בלי הודעת ביטול אולי תוקן, בוטל או פקע מאז.</p>
          <p>כשאנחנו יודעים שחוק בוטל, „החוק בוטל” מופיע לפני כל דבר אחר, עם קישור לחוק שביטל אותו. שם של חוק לבדו לא מספיק: צריך לקרוא את הנוסח שפורסם. אם רק בינה מלאכותית קראה אותו, זה כתוב בהודעה.</p>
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
        <Part title="מה קורה לעמדות שלך">
          <p>ההשוואה והסינון נעשים בדפדפן. האתר תמיד טוען את כל הרשימה, כך שאי אפשר ללמוד ממנה מה סיננת. בלי חשבון, העמדות נשמרות רק בדפדפן הזה. בחשבון הן נשמרות רק אם אישרת, ואפשר למחוק אותן בכל רגע.</p>
        </Part>
        <Part title="הנושאים">
          <p>לכל נושא שני קצוות. אף אחד מהם אינו „הנכון”.</p>
          {axes.isError && <LoadError text="לא הצלחנו לטעון את הנושאים." onRetry={() => axes.refetch()} />}
          <ul className="divide-y divide-line">
            {axes.data?.map((a) => (
              <li key={a.key} className="py-4">
                <h3 className="font-semibold">{a.name}</h3>
                <div className="mt-1 grid grid-cols-2 gap-4">
                  <p>{a.negative_pole}</p>
                  <p className="border-s border-line ps-4">{a.positive_pole}</p>
                </div>
              </li>
            ))}
          </ul>
        </Part>
      </div>
    </div>
  )
}

const N = ({ children }: { children: ReactNode }) => <span dir="ltr">{children}</span>

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-3 py-8 md:grid-cols-[14rem_minmax(0,1fr)]">
      <h2 className="text-heading">{title}</h2>
      <div className="max-w-2xl space-y-3">{children}</div>
    </section>
  )
}
