"""What people read before anything of theirs is kept, and whether we may offer to keep it.

The text is only here, and the page shows what the server sends, so the two can't differ.
"""

import hashlib

from .configuration import settings
from .sealing import can_seal

# Raise it when the meaning of the text below changes, such as the purpose. Then everyone is asked
# again. Another operator, contact, receiver or country changes the version by itself.
TEXT_VERSION = 3

# Most of the sentences here are the law reviewer's. Change one only together with them.
STATEMENT = "אני בן או בת 18 ומעלה, ומסכים או מסכימה לשמירת תשובותיי ולאחסונן מחוץ לישראל כמפורט כאן."

# Beside the button that leads to Google, before the click.
JOINING = "בלחיצה על „להמשיך עם Google” אישרת שגילך 18 ומעלה, והסכמת לשמירת השם, האימייל והמספר הפנימי שלך מחוץ לישראל, כמפורט כאן."


def _operator() -> dict[str, str]:
    about = settings.operator
    return {"operator name": about.name, "operator contact": about.contact, "host": about.host, "host country": about.host_country,
            "host company": about.host_company}


def missing_for_storing() -> list[str]:
    """What the server lacks to keep answers, for the log."""
    missing = [name for name, value in _operator().items() if not value.strip()]
    return missing if can_seal() else [*missing, "a 32 byte answers key"]


def storing_allowed() -> bool:
    """Asked again at every save, whatever the page offered."""
    return not missing_for_storing()


def joining_allowed() -> bool:
    """An account keeps a name and an email, so whoever joins must be told who keeps them, and where."""
    return all(value.strip() for value in _operator().values())


def consent_version() -> str:
    who = "\n".join(value.strip() for value in _operator().values())
    return f"{TEXT_VERSION}-{hashlib.sha256(who.encode()).hexdigest()[:12]}"


def _where() -> list[str]:
    who = settings.operator
    return [
        f"המידע נמצא בשרת ב{who.host_country}, אצל {who.host}, חברה {who.host_company}. ייתכן שלחברה ולספקים שלה תהיה גישה אליו גם ממדינות אחרות, לצורך אחסון ותפעול.",
        "לא נמסור את המידע לאף אחד אחר, אלא אם החוק יחייב אותנו.",
    ]


RIGHTS = "לפי חוק הגנת הפרטיות יש לך זכות לעיין במידע שעליך (סעיף 13) ולבקש לתקן אותו (סעיף 14). אפשר לעשות זאת בדף החשבון או בפנייה אלינו."


def _after_deleting(what: str) -> str:
    """How long a deletion is remembered is in app/forgetting.py."""
    return (f"מידע שנמחק יכול להישאר בגיבויים עד {settings.operator.backup_days} ימים. כדי שלא יחזור משם, אנחנו רושמים {what}, "
            "עם המספר הפנימי של החשבון ומועד המחיקה, בלי שם ובלי תשובות. הרישום נמחק אחרי כ־8 ימים.")


def answers_notice() -> list[str]:
    who = settings.operator
    return [
        "מסירת התשובות היא מרצונך. שום חוק לא מחייב אותך למסור אותן, ובלי הסכמה הן לא נשמרות אצלנו והאתר ממשיך לעבוד.",
        "התשובות מלמדות על הדעות הפוליטיות שלך. אנחנו משתמשים בהן רק כדי להראות לך איך כל חוק מתיישב איתן, בכל מכשיר שבו נכנסת לחשבון.",
        f"את המאגר מנהל: {who.name}. ליצירת קשר: {who.contact}.",
        *_where(),
        "התשובות נשמרות מוצפנות. ההצפנה מגינה עליהן אם יודלף עותק של המאגר, אבל לא מפני מי ששולט בשרת עצמו.",
        "בכל רגע אפשר לראות את מה ששמור, לתקן, למחוק, ולבטל את ההסכמה. ביטול ההסכמה מוחק את התשובות.",
        RIGHTS,
        "אנחנו שומרים גם מתי הסכמת, לאיזה נוסח, ומתי ביטלת את ההסכמה. הרישום הזה נמחק עם החשבון.",
        _after_deleting("שהתשובות נמחקו"),
    ]


def account_notice() -> list[str]:
    who = settings.operator
    return [
        "כדי לפתוח חשבון אנחנו שומרים את השם, את כתובת האימייל ואת המספר הפנימי שלך ב־Google, כפי ש־Google מוסרת אותם, וגם את מועד ההצטרפות. הם משמשים רק לזיהוי שלך בכניסה ולהצגת פרטי החשבון שלך.",
        "פתיחת חשבון היא מרצונך, ושום חוק לא מחייב אותה. האתר עובד גם בלי חשבון.",
        f"את המאגר מנהל: {who.name}. ליצירת קשר: {who.contact}.",
        *_where(),
        "הכניסה נעשית דרך Google. לכן Google יודעת שנכנסת לאתר הזה ומתי, ומטפלת במידע הזה לפי מדיניות הפרטיות שלה. היא מוסרת לנו את השם, האימייל והמספר הפנימי שלך. היא שולחת גם קישור לתמונה, ואנחנו לא שומרים אותו. את התשובות לשאלון אנחנו לא מוסרים לה.",
        "חשבון אפשר לפתוח רק מגיל 18. מתחת לגיל הזה אפשר להשתמש באתר בלי חשבון, והתשובות נשמרות רק בדפדפן.",
        "אפשר לראות את המידע ולמחוק את החשבון בכל רגע, בדף החשבון. לפני מחיקה ייתכן שנבקש להיכנס שוב.",
        RIGHTS,
        "השם והאימייל מתעדכנים מ־Google בכל כניסה. כדי לתקן אותם, צריך לשנות אותם שם ולהיכנס שוב.",
        "אנחנו שומרים גם מתי הסכמת ולאיזה נוסח. הרישום הזה נמחק עם החשבון.",
        _after_deleting("שהחשבון נמחק"),
    ]
