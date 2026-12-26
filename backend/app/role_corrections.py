"""Rows of roles in the Knesset's feed that we know to be wrong.

Kept by hand. The import applies them, and every report lists them and says when the feed has
changed such a row, so that someone looks again.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date

from .covered import FIRST_COVERED_DAY


@dataclass(frozen=True)
class ClosedMinistry:
    """A role that the feed goes on listing after its ministry was closed. It ends on that day,
    and a row that starts later isn't stored."""

    # The row as it was when we looked.
    person_id: int
    title: str
    start: date
    end: date

    closed_on: date
    why: str
    basis: str
    source_url: str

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

# By the feed's id of the row.
CORRECTIONS = {
    24216: ClosedMinistry(23594, "השר לנושאים אסטרטגיים", *_IN_THE_24TH, *_STRATEGIC),
    30321: ClosedMinistry(23594, "השר לנושאים אסטרטגיים", *_IN_THE_25TH, *_STRATEGIC),
    24217: ClosedMinistry(23631, "שרת משאבי המים", *_IN_THE_24TH, *_WATER),
    30343: ClosedMinistry(23631, "שרת משאבי המים", *_IN_THE_25TH, *_WATER),
}


def correct(id_: int, person_id: int, title: str, start: date, end: date) -> tuple[date | None, str] | None:
    """When the role ended, or None if it isn't stored, with a line for the report. None if we
    have nothing to correct in this row."""
    known = CORRECTIONS.get(id_)
    if known is None:
        return None
    if (person_id, title) != (known.person_id, known.title):
        # No longer the role that we know to be wrong.
        return end, f"LOOK AGAIN: the row is now of person {person_id}, „{title}”, so it is shown as in the feed"
    ends = min(end, known.closed_on) if start <= known.closed_on else None
    done = f"ends on {ends}" if ends else "not shown"
    said = f"„{title}”, {start} to {end} in the feed: {done}, since {known.why}. {known.basis} {known.source_url}"
    if (start, end) != (known.start, known.end):
        said = f"LOOK AGAIN, the feed had {known.start} to {known.end}: {said}"
    return ends, said


def missing(ids: Collection[int], older: bool) -> list[str]:
    """Corrected rows that the feed no longer has."""
    return [f"row {id_}: LOOK AGAIN, the feed no longer has it („{known.title}”)"
            for id_, known in CORRECTIONS.items() if known.older == older and id_ not in ids]
