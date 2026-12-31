"""Corrections to texts and tags that the AI wrote about laws.

Kept by hand. `apply_analysis` applies them, so every place that shows or counts the analysis has
the corrected one. The AI's own words stay in `decision_analyses`. A correction holds only while the
AI's words are exactly the ones we corrected: a new analysis with other words is shown as it is.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, kw_only=True)
class TextCorrection:
    # The Knesset's number of the bill.
    bill: str
    # The axis of the tag. None: the summary.
    axis: str | None = None
    # What the AI wrote: the summary, or the explanation of the tag.
    ai: str
    # What the site shows. None: the tag is left out.
    ours: str | None
    # The rest of a tag that is left out.
    direction: int | None = None
    quote: str | None = None

    why: str
    decided_on: date

    def fits(self, summary: str, tags: Iterable[dict]) -> bool:
        """Whether an analysis says exactly what we corrected."""
        if self.axis is None:
            return summary == self.ai
        return any(
            tag["axis"] == self.axis and tag["explanation"] == self.ai
            and (self.ours is not None or (tag["direction"], tag["quote"]) == (self.direction, self.quote))
            for tag in tags)


CORRECTIONS = (
    TextCorrection(
        bill="2168881", decided_on=date(2026, 12, 29),
        why="a false fact: the official summary says it only of the request and of the committee's decision",
        ai=(
            "החוק מקפיא הליכי מעצר, חקירה ואכיפה נגד תלמידי ישיבות שמיועדים לשירות ביטחון, בגין עבירות היעדרות "
            "מהשירות, ומפסיק הליכים נגד מי שכבר הועמד לדין. ההסדר חל על מי שעומד בתנאים, ובהם לימודים תורניים של "
            "45 שעות שבועיות לפחות (40 בכולל), ועדה צבאית בוחנת כל בקשה, ובישיבות ייערכו ביקורות. זוהי הוראת שעה "
            "שתוקפה נקבע עד 30 בנובמבר 2026, והיא אינה נחשבת לפטור משירות או להסדרת מעמד."),
        ours=(
            "החוק מקפיא הליכי מעצר, חקירה ואכיפה נגד תלמידי ישיבות שמיועדים לשירות ביטחון, בגין עבירות היעדרות "
            "מהשירות, ומפסיק הליכים נגד מי שכבר הועמד לדין. ההסדר חל על מי שעומד בתנאים, ובהם לימודים תורניים של "
            "45 שעות שבועיות לפחות (40 בכולל), ועדה צבאית בוחנת כל בקשה, ובישיבות ייערכו ביקורות. זוהי הוראת שעה "
            "שתוקפה נקבע עד 30 בנובמבר 2026. הגשת הבקשה או החלטת הוועדה אינן נחשבות לבקשה לפטור משירות או להסדרת "
            "מעמד."),
    ),
    TextCorrection(
        bill="2168881", axis="conscription", decided_on=date(2026, 12, 29),
        why="the same false fact as in the summary",
        ai=(
            "החוק קובע הסדר זמני וייחודי לתלמידי ישיבות, שלפיו לא יינקטו נגדם הליכי אכיפה בגין היעדרות מהשירות "
            "אם הם עומדים בתנאי הלימודים, אף שאינו מעניק להם פטור משירות."),
        ours=(
            "החוק קובע הסדר זמני וייחודי לתלמידי ישיבות, שלפיו לא יינקטו נגדם הליכי אכיפה בגין היעדרות מהשירות "
            "אם הם עומדים בתנאי הלימודים."),
    ),
    TextCorrection(
        bill="2197901", axis="religion_state", decided_on=date(2026, 12, 29),
        why="the law covers Sharia courts as well",
        ai=(
            "החוק מעניק לבתי דין דתיים, ובהם בתי הדין הרבניים, סמכות לדון כבוררים בעניינים אזרחיים לפי הדין הדתי "
            "בהסכמת הצדדים, וכך מרחיב את מקומו של הדין הדתי במערכת המשפט."),
        ours=(
            "החוק מעניק לבתי דין דתיים, רבניים ושרעיים, סמכות לדון כבוררים בעניינים אזרחיים לפי הדין הדתי בהסכמת "
            "הצדדים, וכך מרחיב את מקומו של הדין הדתי במערכת המשפט."),
    ),
    TextCorrection(
        bill="2198907", decided_on=date(2026, 12, 29),
        why="the last sentence was about the source, not the law",
        ai=(
            "חוק היסוד קובע כי לימוד התורה הוא ערך יסוד במורשת העם היהודי ובמדינת ישראל. זוהי קביעה עקרונית "
            "במעמד של חוק יסוד. התקציר הרשמי אינו מפרט זכויות, חובות או תקציבים הנובעים ממנה."),
        ours=(
            "חוק היסוד קובע כי לימוד התורה הוא ערך יסוד במורשת העם היהודי ובמדינת ישראל. זוהי קביעה עקרונית "
            "במעמד של חוק יסוד."),
    ),
    TextCorrection(
        bill="2203895", decided_on=date(2026, 12, 29),
        why="the larger grant isn't for one year only",
        ai=(
            "החל משנת 2024, הורים לילדים בגילאים 6-18 זכאים לנקודת זיכוי אחת נוספת במס הכנסה בשל כל ילד בגילאים "
            "אלה. באותה שנה גדל גם מענק העבודה (מס הכנסה שלילי) לאב עובד ולאב עצמאי, כך שיהיה שווה למענק הניתן "
            "לאם עובדת ולאם עצמאית, בהתאמה. החל משנת 2025 גיל הזכאות למענק העבודה יורד ל-21."),
        ours=(
            "החל משנת 2024, הורים לילדים בגילאים 6-18 זכאים לנקודת זיכוי אחת נוספת במס הכנסה בשל כל ילד בגילאים "
            "אלה. החל מאותה שנה גדל גם מענק העבודה (מס הכנסה שלילי) לאב עובד ולאב עצמאי, כך שיהיה שווה למענק "
            "הניתן לאם עובדת ולאם עצמאית, בהתאמה. החל משנת 2025 גיל הזכאות למענק העבודה יורד ל-21."),
    ),
    TextCorrection(
        bill="2223234", axis="welfare", decided_on=date(2026, 12, 29),
        why="it says that services are expanded, while the law raises a tax and freezes amounts, allowances among them",
        direction=-2,
        ai=(
            "החוק מטיל מס יסף נוסף על הכנסה ממקורות הוניים ומקפיא עדכוני סכומים במס, ולכן הוא מגדיל את חיובי המס "
            "ומתרחק מהקוטב של צמצום המיסים, אף שאינו מרחיב בעצמו שירותים או קצבאות."),
        quote="הוטל מס יסף נוסף של 2% על הכנסה ממקורות הוניים",
        ours=None,
    ),
    TextCorrection(
        bill="2203895", axis="social_values", decided_on=date(2026, 12, 29),
        why="it rests on a side matter of the law",
        direction=-1,
        ai=(
            "החוק משווה את סכום מענק העבודה של אבות לזה של אימהות, וכך מבטל הבחנה בין הורים לפי מגדר בסכום המענק."),
        quote="כך שיהיה שווה לסכום המענק הניתן לאם עובדת ולאם שהיא עצמאית (בהתאמה) החל משנת 2024",
        ours=None,
    ),
    # Version 4 of the prompt.
    TextCorrection(
        bill="2203895", axis="social_values", decided_on=date(2026, 12, 29),
        why="it rests on a side matter of the law",
        direction=-1,
        ai=(
            "החוק משווה את סכום מענק העבודה של אב עובד ושל אב עצמאי לסכום שמקבלות אם עובדת ואם עצמאית, בהתאמה, "
            "החל משנת 2024."),
        quote=(
            "החוק מגדיל את סכום מענק העבודה (מס הכנסה שלילי) הניתן לאב עובד ולאב שהוא עצמאי, כך שיהיה שווה לסכום "
            "המענק הניתן לאם עובדת ולאם שהיא עצמאית (בהתאמה) החל משנת 2024"),
        ours=None,
    ),
    TextCorrection(
        bill="2197909", axis="judiciary", decided_on=date(2026, 12, 29),
        why="a slip in the Hebrew",
        ai=(
            "הממשלה רשאית להחליט שהיא או גורמים אחרים ברשות המבצעת אינם חייבים לראות בחוות דעת בכתב של היועץ "
            "המשפטי לממשלה כמשקפת את הדין הקיים, למעט לעניין הפעלת סמכויות בתחום המשפט הפלילי."),
        ours=(
            "הממשלה רשאית להחליט שהיא או גורמים אחרים ברשות המבצעת אינם חייבים לראות חוות דעת בכתב של היועץ "
            "המשפטי לממשלה כמשקפת את הדין הקיים, למעט לעניין הפעלת סמכויות בתחום המשפט הפלילי."),
    ),
    TextCorrection(
        bill="2201200", axis="judiciary", decided_on=date(2026, 12, 29),
        why="each side has more than one representative, and one of them is enough",
        ai=(
            "בחירת שופט לבית המשפט העליון תחייב את תמיכתם של נציג הקואליציה ונציג האופוזיציה בוועדה, ולא תחייב "
            "את הסכמתו של אחד השופטים החברים בה."),
        ours=(
            "בחירת שופט לבית המשפט העליון תחייב את תמיכתם של אחד מנציגי הקואליציה ואחד מנציגי האופוזיציה בוועדה, "
            "ולא תחייב את הסכמתו של אחד השופטים החברים בה."),
    ),
    TextCorrection(
        bill="2198907", decided_on=date(2026, 12, 29),
        why="the second sentence only repeats what kind of law it is",
        ai=(
            "חוק היסוד קובע כי לימוד התורה הוא ערך יסוד במורשת העם היהודי ובמדינת ישראל. הקביעה נעשית בחוק-יסוד."),
        ours=(
            "חוק היסוד קובע כי לימוד התורה הוא ערך יסוד במורשת העם היהודי ובמדינת ישראל."),
    ),
    TextCorrection(
        bill="2199298", decided_on=date(2026, 12, 31),
        why="the summary leaves out what is central to the law, and the official summary says it",
        ai=(
            'שר הביטחון יורה למפקד כוחות צה"ל ביהודה והשומרון לתקן את הצו בדבר הוראות ביטחון, כך שעל תושב האזור '
            "(למעט אזרח ישראלי או תושב ישראל) שגרם בכוונה למותו של אדם במעשה טרור יוטל עונש מוות, אלא אם מצא בית "
            "המשפט הצבאי נסיבות מיוחדות שבשלן ראוי להטיל מאסר עולם. בחוק העונשין נקבע שמי שגרם למותו של אדם "
            "במטרה לשלול את קיומה של מדינת ישראל, בנסיבות של מעשה טרור, דינו מיתה או מאסר עולם בלבד. גזר דין "
            "מוות יבוצע בתלייה בתוך 90 ימים מיום שהפך לחלוט, וראש הממשלה רשאי לבקש מבית המשפט לעכב את הביצוע "
            "מסיבות מיוחדות לתקופה מצטברת של עד 180 ימים."),
        ours=(
            'שר הביטחון יורה למפקד כוחות צה"ל ביהודה והשומרון לתקן את הצו בדבר הוראות ביטחון, כך שעל תושב האזור '
            "(למעט אזרח ישראלי או תושב ישראל) שגרם בכוונה למותו של אדם במעשה טרור יוטל עונש מוות, אלא אם מצא בית "
            "המשפט הצבאי נסיבות מיוחדות שבשלן ראוי להטיל מאסר עולם. בחוק העונשין נקבע שמי שגרם למותו של אדם "
            "במטרה לשלול את קיומה של מדינת ישראל, בנסיבות של מעשה טרור, דינו מיתה או מאסר עולם בלבד. גזר דין "
            "מוות יבוצע בתלייה בתוך 90 ימים מיום שהפך לחלוט, וראש הממשלה רשאי לבקש מבית המשפט לעכב את הביצוע "
            "מסיבות מיוחדות לתקופה מצטברת של עד 180 ימים. סמכותו של בית המשפט הצבאי לגזור עונש מוות לא תותנה "
            'בבקשת התביעה או בהחלטה פה אחד של השופטים, ומפקד כוחות צה"ל באזור לא יהיה רשאי לחון, להקל או להמיר '
            "את העונש."),
    ),
)


def corrections_of(bill: str, summary: str, tags: Iterable[dict]) -> list[TextCorrection]:
    """Those that hold for an analysis, given as the AI wrote it."""
    tags = list(tags)
    return [c for c in CORRECTIONS if c.bill == bill and c.fits(summary, tags)]
