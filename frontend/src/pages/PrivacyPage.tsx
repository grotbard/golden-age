import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Notice, useConsentText } from '../components/Consent'
import { ListSkeleton, LoadError } from '../components/Notes'
import { formatDate } from '../lib/format'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

/** The day the text was last changed. By hand, together with the text here or in the server's app/consent.py. */
const UPDATED = '2026-12-31'

/**
 * What is kept about a visitor. The parts about accounts are the server's own
 * texts, the ones people agree to. The rest describes this code: whoever adds a
 * cookie, a log line, another host or anything to the browser's storage changes it too.
 */
export function PrivacyPage() {
  useTitle('מדיניות הפרטיות')
  const { config, loading, reload } = useSession()
  return (
    <div className="wrap py-10">
      <h1 className="text-title">מדיניות הפרטיות</h1>
      <p className="mt-3 max-w-2xl text-lg">מה נשמר, איפה, ומה לא נשמר.</p>
      <p className="mt-1 text-sm text-ink-soft">עודכן ב־{formatDate(UPDATED)}.</p>
      <div className="mt-8 divide-y divide-line border-t-2 border-ink">
        <Part title="בלי חשבון">
          <p>אפשר להשתמש בכל האתר בלי חשבון. התשובות לשאלון נשמרות אז רק בדפדפן הזה ולא נשלחות אלינו. גם ההשוואה בין החוקים לעמדות שלך נעשית בדפדפן.</p>
          <p>הדפדפן זוכר גם אם בחרת להמשיך בלי חשבון. עד סגירת הלשונית הוא זוכר את הסינון לפי העמדות, את הסינון והסדר לפי ימין, שמאל וציון, את המקום ברשימה ואת הדף שאליו לחזור אחרי הכניסה.</p>
          <p>את התשובות אפשר למחוק ב„<Link to="/views" className="link">העמדות שלי</Link>”. מי שמשתמש באותו דפדפן יכול לראות אותן, ולכן במחשב משותף כדאי למחוק אותן בסוף.</p>
        </Part>
        <Part title="מה השרת רושם">
          <p>השרת שלנו רושם כל פנייה אליו: מתי, איזו כתובת באתר התבקשה ואם הפנייה הצליחה. כך נרשם, למשל, שמישהו פתח דף של חוק מסוים. כתובת של רשימה יכולה לכלול מילות חיפוש, נושא או כנסת שבחרת. התשובות לשאלון והסינון לפי העמדות שלך אף פעם לא נמצאים בכתובת.</p>
          <p>ביומן שלנו לא נרשמים כתובת הרשת (IP) של מי שנכנס לאתר, השם או האימייל. אבל כל פנייה עוברת דרך חברת האחסון של האתר, והיא רואה את כתובת הרשת ויכולה לרשום אותה.</p>
        </Part>
        <Part title="עוגיות וגורמים אחרים">
          <p>בלי כניסה לחשבון האתר לא שומר עוגיות. בכניסה נשמרות שתי עוגיות: אחת מגינה על המעבר ל־Google ובחזרה, לכל היותר 10 דקות. השנייה מזהה את החשבון, עד היציאה ולכל היותר 14 ימים.</p>
          {/* The wording of the law reviewer. */}
          <p>הכניסה נעשית דרך Google. לכן Google יודעת שנכנסת לאתר הזה ומתי, ומטפלת במידע הזה לפי מדיניות הפרטיות שלה. היא מוסרת לנו את השם, האימייל והמספר הפנימי שלך. היא שולחת גם קישור לתמונה, ואנחנו לא שומרים אותו. את התשובות לשאלון אנחנו לא מוסרים לה.</p>
          <p>אין באתר פרסומות או כלי מעקב, והדפים לא טוענים שום דבר מאתרים אחרים. קישור למסמך של הכנסת מוביל לאתר שלה, ושם חלים הכללים שלה.</p>
        </Part>
        <Part title="עם חשבון">
          {loading ? <ListSkeleton />
            : !config ? <LoadError text="לא הצלחנו לטעון את הפרטים על חשבונות." onRetry={reload} byHand />
            : config.google_enabled ? <Notice lines={config.notice} />
            : <Closed />}
        </Part>
        {config?.storing && <Answers />}
        {config?.google_enabled && !config.storing && (
          <Part title="התשובות בחשבון"><p>כרגע אי אפשר לשמור תשובות בחשבון.</p></Part>
        )}
        <Part title="לאן פונים">
          {config?.contact && <p>אפשר לפנות אלינו בכל שאלה על פרטיות, גם בלי חשבון: <bdi>{config.contact}</bdi></p>}
          <p>אפשר לפנות גם לרשות להגנת הפרטיות.</p>
        </Part>
      </div>
    </div>
  )
}

function Closed() {
  return (
    <>
      <p>כרגע אי אפשר להצטרף או להיכנס לחשבון, ולכן אנחנו לא אוספים שם, אימייל או תשובות לשאלון.</p>
      <p>לפני שההצטרפות תיפתח יופיע כאן מה נשמר בחשבון, מי מנהל את המאגר, איך לפנות, איפה המידע נמצא ואיך מוחקים אותו.</p>
    </>
  )
}

/** Before they are asked, and in the same words. */
function Answers() {
  const { text, load } = useConsentText(true)
  return (
    <Part title="התשובות בחשבון">
      {text === undefined ? <ListSkeleton /> : text === null ? <LoadError text="לא הצלחנו לטעון את הפרטים על שמירת התשובות." onRetry={load} byHand /> : (
        <>
          <p>ההצטרפות לא שומרת את התשובות. הן נשמרות בחשבון רק אחרי שמאשרים את המשפט הזה:</p>
          <p className="font-medium">„{text.statement}”</p>
          <Notice lines={text.notice} />
        </>
      )}
    </Part>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-3 py-8 md:grid-cols-[14rem_minmax(0,1fr)]">
      <h2 className="text-heading">{title}</h2>
      <div className="max-w-2xl space-y-3">{children}</div>
    </section>
  )
}
