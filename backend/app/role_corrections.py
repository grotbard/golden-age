"""Rows of roles in the Knesset's feed that we know to be wrong.

Kept by hand. The import applies them, and every report lists them and says when the feed has
changed such a row, so that someone looks again.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date

from .covered import FIRST_COVERED_DAY


@dataclass(frozen=True)
class Correction:
    """A role that the feed lists for too long. It ends on `ends_on`, and a row that starts later
    isn't stored."""

    # The row as it was when we looked.
    person_id: int
    title: str
    start: date
    end: date

    ends_on: date
    why: str
    basis: str
    source_url: str
    # We don't know the day itself, only that it wasn't later. The site says so.
    at_the_latest: bool = False

    @property
    def older(self) -> bool:
        return self.start < FIRST_COVERED_DAY


_CLOSED = date(2021, 8, 3)
_YNET = "https://www.ynet.co.il/news/article/hyrn00wiyy"
_STRATEGIC = (
    _CLOSED, "the Knesset approved that day that Lapid stops being its minister, and the government had closed the ministry",
    "The Knesset's vote record 34870, read in its feed, and a copy of government decision 136 of 19 July 2021. Both read by AI.", _YNET)
_WATER = (
    _CLOSED, "the Knesset approved that day closing the ministry, and that Elharar stops being its minister",
    "The Knesset's vote records 34875 and 34876, read in its feed by AI. By government decision 134 of 19 July 2021, "
    "whose text we have no record of reading.", _YNET)
_IN_THE_24TH, _IN_THE_25TH = (date(2021, 6, 13), date(2022, 11, 15)), (date(2022, 11, 15), date(2022, 12, 29))



def _acting(person_id: int, title: str, end: date, ends_on: date) -> Correction:
    """Those who stood in for the ministers who left in July 2025."""
    return Correction(
        person_id, title, date(2025, 7, 29), end, ends_on,
        "government decision 3290 of 29 July 2025 limits it to three months from the day the previous minister left",
        "AI read the decision in a copy, not on gov.il. The day is our own calculation, from the end of the previous "
        "minister's role in the feed. Haaretz reported on 23 October 2025 that the acting terms had expired.",
        "https://next.obudget.org/i/gov_decisions/c91aff25-2ea9-4d4c-a688-0668c5ecd065", True)


_NOVEMBER, _DECEMBER = date(2025, 11, 24), date(2025, 12, 24)
_KATZ, _LEVIN = 556, 12951

# By the feed's id of the row.
CORRECTIONS = {
    24216: Correction(23594, "השר לנושאים אסטרטגיים", *_IN_THE_24TH, *_STRATEGIC),
    30321: Correction(23594, "השר לנושאים אסטרטגיים", *_IN_THE_25TH, *_STRATEGIC),
    24217: Correction(23631, "שרת משאבי המים", *_IN_THE_24TH, *_WATER),
    30343: Correction(23631, "שרת משאבי המים", *_IN_THE_25TH, *_WATER),
    32366: _acting(_KATZ, "ממלא מקום שר הבריאות", _NOVEMBER, date(2025, 10, 20)),
    32367: _acting(_KATZ, "ממלא מקום שר הרווחה והביטחון החברתי", _NOVEMBER, date(2025, 10, 20)),
    32368: _acting(_LEVIN, "ממלא מקום שר הפנים", _DECEMBER, date(2025, 10, 22)),
    32369: _acting(_LEVIN, "ממלא מקום שר העבודה", _NOVEMBER, date(2025, 10, 20)),
    32370: _acting(_LEVIN, "ממלא מקום השר לשירותי דת", _NOVEMBER, date(2025, 10, 20)),
}


def ends_at_the_latest(id_: int, end: date) -> bool:
    """Whether this stored end is only the latest possible one."""
    known = CORRECTIONS.get(id_)
    return known is not None and known.at_the_latest and end == known.ends_on


def correct(id_: int, person_id: int, title: str, start: date, end: date) -> tuple[date | None, str] | None:
    """When the role ended, or None if it isn't stored, with a line for the report. None if we
    have nothing to correct in this row."""
    known = CORRECTIONS.get(id_)
    if known is None:
        return None
    if (person_id, title) != (known.person_id, known.title):
        # No longer the role that we know to be wrong.
        return end, f"LOOK AGAIN: the row is now of person {person_id}, „{title}”, so it is shown as in the feed"
    ends = min(end, known.ends_on) if start <= known.ends_on else None
    done = f"ends on {ends}" if ends else "not shown"
    if ends and ends_at_the_latest(id_, ends):
        done += " at the latest"
    said = f"„{title}”, {start} to {end} in the feed: {done}, since {known.why}. {known.basis} {known.source_url}"
    if (start, end) != (known.start, known.end):
        said = f"LOOK AGAIN, the feed had {known.start} to {known.end}: {said}"
    return ends, said


def missing(ids: Collection[int], older: bool) -> list[str]:
    """Corrected rows that the feed no longer has."""
    return [f"row {id_}: LOOK AGAIN, the feed no longer has it („{known.title}”)"
            for id_, known in CORRECTIONS.items() if known.older == older and id_ not in ids]
