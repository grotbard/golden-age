"""The policy axes laws are tagged on and users position themselves on.

Each axis runs from -2 (`negative_pole`) to +2 (`positive_pole`). The sign is
a convention, not a judgement: neither pole is "good", and both are worded the
way their own supporters would accept. Statements alternate between poles
(`statement_sign`) so agreeing with everything does not build a coherent
profile. Changing an axis's meaning, or what the model is asked, requires bumping
ANALYSIS_VERSION.
"""

from dataclasses import asdict, dataclass

ANALYSIS_VERSION = 5


@dataclass(frozen=True)
class Axis:
    key: str
    name: str
    negative_pole: str
    positive_pole: str
    statement: str
    statement_sign: int  # +1: agreeing means the positive pole


AXES: tuple[Axis, ...] = (
    Axis("economy", "כלכלה ורגולציה", "מעורבות ופיקוח של המדינה במשק", "שוק חופשי ופחות רגולציה",
         "עדיף שהמדינה תתערב פחות בעסקים ובמחירים, גם אם ההגנה על צרכנים ועובדים תצטמצם.", 1),
    Axis("welfare", "רווחה ומיסים", "יותר שירותים וקצבאות, גם במחיר של יותר מיסים", "פחות מיסים, גם במחיר של פחות שירותים וקצבאות",
         "נכון להרחיב שירותים וקצבאות, גם אם לשם כך יועלו מיסים.", -1),
    Axis("religion_state", "דת ומדינה", "הפרדה בין דת למדינה", "חיזוק מקומה של היהדות במרחב הציבורי ובחוק",
         "נכון שלמסורת ולהלכה היהודית יהיה ביטוי בחוקי המדינה.", 1),
    Axis("judiciary", "מערכת המשפט", "ביקורת שיפוטית ומוסדות פיקוח עצמאיים חזקים", "יותר כוח לנבחרי הציבור מול בתי המשפט והייעוץ המשפטי",
         "בתי המשפט צריכים להיות מוסמכים לבטל חוקים שפוגעים בזכויות יסוד.", -1),
    Axis("security_liberties", "ביטחון וחירויות", "הגנה על פרטיות וזכויות הפרט", "הרחבת סמכויות גורמי הביטחון והאכיפה",
         "נכון לתת למשטרה ולגופי הביטחון סמכויות רחבות יותר, גם במחיר של פגיעה בפרטיות.", 1),
    Axis("territories", "יהודה ושומרון / הגדה המערבית", "היפרדות והסדר מדיני", "הרחבת ההתיישבות והריבונות הישראלית",
         "ישראל צריכה לשאוף להיפרדות מדינית מהפלסטינים.", -1),
    Axis("national_identity", "זהות המדינה ומיעוטים", "דגש על שוויון אזרחי וזכויות המיעוטים", "דגש על אופייה הלאומי היהודי של המדינה",
         "נכון שהחוק יבטא קודם כול את היותה של ישראל מדינת הלאום של העם היהודי.", 1),
    Axis("conscription", "גיוס ושירות", "חובת שירות שווה לכולם", "הסדר מיוחד ללומדי תורה",
         "חובת הגיוס צריכה לחול באופן שווה, גם על תלמידי ישיבות.", -1),
    Axis("social_values", "משפחה, מגדר וחברה", "הרחבת ההכרה בשוויון מגדרי ובמגוון משפחות", "שמירה על ערכי המשפחה המסורתית",
         "נכון שהמדינה תעדיף בחקיקה את מודל המשפחה המסורתי.", 1),
    Axis("environment", "סביבה ופיתוח", "הגנה על הסביבה גם במחיר כלכלי", "עדיפות לפיתוח ולהוזלת עלויות",
         "נכון להחמיר בכללים סביבתיים, גם אם זה מייקר או מעכב פיתוח.", -1),
)

AXES_BY_KEY = {axis.key: axis for axis in AXES}


def axes_payload() -> list[dict]:
    return [asdict(axis) for axis in AXES]
