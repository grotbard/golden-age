import { useAxes } from '../lib/queries'
import { THRESHOLD } from '../lib/verdict'

export function MethodPage() {
  const axes = useAxes()
  return (
    <div className="space-y-8">
      <h1 className="text-3xl font-bold">איך זה עובד</h1>
      <section className="space-y-2">
        <h2 className="text-xl font-bold">מאיפה המידע</h2>
        <p>רשימת החוקים, התקצירים הרשמיים והמסמכים מגיעים מהמאגר הפתוח של הכנסת. כרגע האתר כולל חוקים שהתקבלו בקריאה שלישית, ועדיין לא החלטות ממשלה.</p>
      </section>
      <section className="space-y-2">
        <h2 className="text-xl font-bold">איך חוק מסווג</h2>
        <p>מודל בינה מלאכותית קורא את התקציר הרשמי ומסמן באילו נושאים החוק משנה את המצב, לאיזה כיוון ובאיזו עוצמה. כל סימון חייב לכלול ציטוט, וסימון שהציטוט שלו לא מופיע בתקציר נמחק. המודל לא מקבל שום מידע עליך. הוא עלול לטעות, ולכן המקור מוצג תמיד.</p>
      </section>
      <section className="space-y-2">
        <h2 className="text-xl font-bold">איך מחושבת התוצאה שלך</h2>
        <p>בכל נושא מכפילים את כיוון החוק (בין ‎−2 ל־2) בעמדה שלך (בין ‎−2 ל־2) ובחשיבות (1 או 2). מחברים את הנושאים ומחלקים בסכום הגבוה ביותר האפשרי, כך שהתוצאה היא בין ‎−1 ל־1.</p>
        <p>תוצאה של {THRESHOLD} ומעלה היא חיובית עבורך, <span dir="ltr">−{THRESHOLD}</span> ומטה שלילית עבורך, וביניהן מעורבת. החישוב נעשה בדפדפן שלך.</p>
        <p>„חיובי” פירושו שהחוק מתקרב לעמדות שסימנת. זו לא קביעה שהחוק טוב או רע, או שהוא משתלם לך כלכלית.</p>
      </section>
      <section>
        <h2 className="text-xl font-bold">הנושאים</h2>
        <ul className="mt-2 divide-y divide-line">
          {axes.data?.map((a) => (
            <li key={a.key} className="py-3">
              <p className="font-bold">{a.name}</p>
              <p>{a.negative_pole} <span aria-label="מול">↔</span> {a.positive_pole}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
