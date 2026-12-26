"""What a law is about: fixed tags, by the Knesset's own subjects or from a person through the API.

They have nothing to do with the political axes (`axes.py`), and never enter an analysis or a
visitor's results. A new value also needs a migration, for the rule in the database.
"""

import enum
from collections.abc import Iterable


class Domain(str, enum.Enum):
    description: str

    def __new__(cls, value: str, description: str):
        member = str.__new__(cls, value)
        member._value_ = value
        member.description = description
        return member

    finance = "finance", "budget, taxes, banks"
    commerce = "commerce", "business, consumers, trade"
    social = "social", "welfare, benefits, work"
    health = "health", "health"
    education = "education", "schools, universities, culture"
    justice = "justice", "courts, criminal and civil law"
    security = "security", "army, police, emergencies"
    interior = "interior", "local government, planning, citizenship"


MOST_DOMAINS = 3


# How the Knesset's subjects (`subjects.py`) become these tags. The grouping is ours.
GROUPS: dict[Domain, tuple[str, ...]] = {
    Domain.finance: ("מיסוי", "בנקאות וכספים", "תקציב", "פנסיה, ביטוח ושוק ההון", "חוקי הסדרים", "מילווה למדינה"),
    Domain.commerce: ("מסחר ותעשייה", "חקלאות", "צרכנות", "תאגידים", "תיירות", "פיתוח והשקעות", "תקשורת", "טכנולוגיה וסייבר"),
    Domain.social: ("רווחה", "תעסוקה", "קליטת עלייה"),
    Domain.health: ("בריאות", "מקצועות הבריאות"),
    Domain.education: ("חינוך", "תרבות", "ספורט", "מדע"),
    Domain.justice: ("משפט פלילי", "משפט אזרחי", "ערכאות שיפוטיות", "ראיות וסדרי דין", "משפט מינהלי", "מעמד אישי"),
    Domain.security: ("ביטחון", "ביטחון הפנים", "מצב חירום"),
    Domain.interior: ("רשויות מקומיות", "בינוי ושיכון", "תכנון ובנייה", "אזרחות, תושבות וכניסה לישראל", "מקרקעין"),
}
# None of the eight fits, so they give no tag.
NO_GROUP = frozenset({
    "בחירות", "דתות", "הגנת הסביבה", "חוץ", "חוק-יסוד", "כנסת", "מועדים", "ניהול נכסים", "ספנות",
    "ראשי המדינה", "שירות הציבור", "תחבורה ובטיחות בדרכים", "תעופה", "תשתיות",
})
GROUP_OF = {subject: domain for domain, subjects in GROUPS.items() for subject in subjects}


def all_topics(subjects: Iterable[str]) -> list[Domain]:
    mine = {GROUP_OF.get(subject) for subject in subjects}
    return [domain for domain in Domain if domain in mine]


def topics(subjects: Iterable[str]) -> list[Domain]:
    """In the order of the list of tags. None if there are too many to say anything."""
    found = all_topics(subjects)
    return found if len(found) <= MOST_DOMAINS else []


def domains_payload() -> list[dict]:
    return [{"key": domain.value, "description": domain.description} for domain in Domain]
