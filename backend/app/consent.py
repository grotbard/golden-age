"""What people read before anything of theirs is kept, and whether we may offer to keep it.

The text is only here, and the page shows what the server sends, so the two can't differ.
"""

import hashlib

from .configuration import settings
from .sealing import can_seal

# Raise it when the meaning of the text below changes, such as the purpose. Then everyone is asked
# again. Another operator, contact, receiver or country changes the version by itself.
TEXT_VERSION = 1

STATEMENT = "אני בן או בת 18 ומעלה, ומסכים או מסכימה לשמירת תשובותיי ולאחסונן מחוץ לישראל כמפורט כאן."


def _operator() -> dict[str, str]:
    about = settings.operator
    return {"operator name": about.name, "operator contact": about.contact, "host": about.host, "host country": about.host_country}


def missing_for_storing() -> list[str]:
    """What the server lacks to keep answers, for the log."""
    missing = [name for name, value in _operator().items() if not value.strip()]
    return missing if can_seal() else [*missing, "a 32 byte answers key"]


def storing_allowed() -> bool:
    """Asked again at every save, whatever the page offered."""
    return not missing_for_storing()


def joining_allowed() -> bool:
    """An account keeps a name and an email, so whoever joins must be told who keeps them."""
    return bool(settings.operator.name.strip() and settings.operator.contact.strip())


def consent_version() -> str:
    who = "\n".join(value.strip() for value in _operator().values())
    return f"{TEXT_VERSION}-{hashlib.sha256(who.encode()).hexdigest()[:12]}"


def answers_notice() -> list[str]:
    who = settings.operator
    return [
        "מסירת התשובות היא מרצונך. שום חוק לא מחייב אותך למסור אותן, ובלי הסכמה הן לא נשמרות אצלנו והאתר ממשיך לעבוד.",
        "התשובות מלמדות על הדעות הפוליטיות שלך. אנחנו משתמשים בהן רק כדי להראות לך איך כל חוק מתיישב איתן, בכל מכשיר שבו נכנסת לחשבון.",
        f"את המאגר מנהל: {who.name}. ליצירת קשר: {who.contact}.",
        f"המידע נמצא אצל חברת האחסון {who.host}, ב{who.host_country}. לא נמסור אותו לאף אחד אחר, אלא אם החוק יחייב אותנו.",
        "התשובות נשמרות מוצפנות. ההצפנה מגינה עליהן אם יודלף עותק של המאגר, אבל לא מפני מי ששולט בשרת עצמו.",
        "בכל רגע אפשר לראות את מה ששמור, לתקן, למחוק, ולבטל את ההסכמה. ביטול ההסכמה מוחק את התשובות.",
        f"מידע שנמחק יכול להישאר בגיבויים עד {who.backup_days} ימים.",
    ]


def account_notice() -> list[str]:
    who = settings.operator
    return [
        "כדי לפתוח חשבון אנחנו שומרים את השם וכתובת האימייל שלך, כפי ש־Google מוסרת אותם, ורק כדי לזהות אותך בכניסה.",
        "פתיחת חשבון היא מרצונך, ושום חוק לא מחייב אותה. האתר עובד גם בלי חשבון.",
        f"את המאגר מנהל: {who.name}. ליצירת קשר: {who.contact}.",
        f"אפשר לראות את המידע, לתקן אותו ולמחוק את החשבון בכל רגע. מידע שנמחק יכול להישאר בגיבויים עד {who.backup_days} ימים.",
    ]
