"""The topic that we give laws ourselves: women and gender equality.

The Knesset has no such subject, so this list is kept by hand. It goes by a law's title, its official
summary and the committee that prepared it, and most laws have no summary, so it is never complete. It says what a law is
about, never whom it helps, and it never enters an analysis or a visitor's results.

It is apart from the Knesset's subjects (`subjects.py`) and from the tags in `domains.py`. It is
read from here whenever laws are shown and isn't stored, so no sync can write or delete it.
"""

import enum
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Decision, DecisionSource


class OurTopic(str, enum.Enum):
    women = "women"


class Rule(str, enum.Enum):
    """Why a law is on the list."""

    # By its title or official summary its own subject is women, equality between women and men,
    # pregnancy, birth or parental leave, or it sets a different rule for women and men.
    subject = "A"
    # The Knesset's committee on the status of women prepared it, alone or with another.
    committee = "B"
    # An amendment to a law of its own on one subject, or that law, if A is true of that law or the
    # committee prepared at least two of its amendments. Never for a general code.
    whole_law = "C"


class RestsOn(str, enum.Enum):
    title = "title"
    summary = "title and summary"
    committee = "committee"


@dataclass(frozen=True)
class KnownLaw:
    # The law, by its bill id in the Knesset's feed.
    bill: int
    # One or more.
    rules: frozenset[Rule]
    reason: str
    rests_on: RestsOn
    # A role such as "law reviewer (AI)", never a name: this file is public.
    checked_by: str
    checked_on: date


# Empty until the list is decided. While it is, the topic isn't on the site or in the report.
WOMEN: tuple[KnownLaw, ...] = ()

# Bills that the report would name, by the words or the committee, that were read and aren't about this, so the report leaves them out.
NOT_WOMEN: frozenset[int] = frozenset()


async def our_topics(db: AsyncSession) -> dict[int, list[OurTopic]]:
    """By the law's id, only of the laws that have one."""
    if not WOMEN:
        return {}
    ids = await db.scalars(select(Decision.id).where(
        Decision.source == DecisionSource.knesset_law, Decision.external_id.in_([str(law.bill) for law in WOMEN])))
    return {id_: [OurTopic.women] for id_ in ids}


# Whole words, with the letters that Hebrew joins to their start: "נשים" is also inside "אנשים".
_START = r"(?<![א-ת\"״])ו?(?:כש|מש|לכש|ש)?[הלבכמ]?ה?"
_WORDS = re.compile(_START + "(?:" + "|".join((
    "נשים", "נשות", "נשי", "אישה", "אשה", "אשת", "עובדת", "חיילת", "חיילות",
    "מגדרי", "מגדרית", "מגדריים", "מגדריות", "שוויון ההזדמנויות בעבודה",
    "הריון", "היריון", "לידה", "יולדת", "יולדות", "מיילדת", "מיילדות", "הפלות", "פוריות", "הנקה", "פונדקאות",
    "נשיאת עוברים", "תרומת ביציות", "הורות", "אימהות", "אמהות", "חד[- ־]הורי(?:ת|ות)?",
    "הטרדה מינית", "הטרדות מיניות", "אלימות במשפחה", "אלימות מינית", "עבריין מין", "עברייני מין", "עביר(?:ת|ות) מין",
    "אונס", "אינוס", "זנות", "סחר בבני אדם", "גט", "עגונ(?:ה|ות)", "מסורב(?:ת|ות)", "גירושין", "נישואין", "שני המינים",
)) + ")(?![א-ת])")
# "להורות" is far more often "to order" than "for parenthood", and "להפלות" is "to discriminate".
_NOT = re.compile(r"(?<![א-ת])ו?ש?ל(?:הורות|הפלות)(?![א-ת])")


def signs(title: str, summary: str | None, committee: str | None) -> list[str]:
    """Why someone should read the law. They never put a law on the list."""
    # The committee has had several names, and joint ones name it inside a longer name.
    found = ["committee"] if "מעמד האישה" in (committee or "") else []
    return found + (["words"] if _WORDS.search(_NOT.sub(" ", f"{title}\n{summary or ''}")) else [])


async def laws_to_read(db: AsyncSession) -> list[dict]:
    """For the report: the laws with a sign that are on neither list."""
    if not WOMEN:
        return []
    known = {law.bill for law in WOMEN} | NOT_WOMEN
    rows = await db.execute(
        select(Decision.external_id, Decision.title, Decision.official_summary, Decision.committee)
        .where(Decision.source == DecisionSource.knesset_law).order_by(Decision.id))
    return [{"bill": int(bill), "title": title, "by": by} for bill, title, summary, committee in rows
            if int(bill) not in known and (by := signs(title, summary, committee))]


async def not_stored(db: AsyncSession) -> list[int]:
    """Bills on the list that we don't have: a mistake in the list."""
    listed = {law.bill for law in WOMEN}
    have = await db.scalars(select(Decision.external_id).where(
        Decision.source == DecisionSource.knesset_law, Decision.external_id.in_([str(bill) for bill in listed])))
    return sorted(listed - {int(bill) for bill in have})
