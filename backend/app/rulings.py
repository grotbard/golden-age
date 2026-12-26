"""Laws that the High Court of Justice ruled on. The Knesset's feed has no rulings, so this
list is kept by hand and may not be complete. The import copies it to the database.

A court that voids a law is not the Knesset repealing it, so it is never in `repeals.py`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Basis, Decision, DecisionSource, Effect, Ruling


@dataclass(frozen=True)
class KnownRuling:
    # The law, by its bill id in the Knesset's feed.
    bill: int
    # As the court writes it, without "בג״ץ".
    case_number: str
    ruled_on: date
    effect: Effect
    # The words of the ruling that say so.
    quote: str
    # The ruling at the court's own site.
    source_url: str
    # Only a day that the ruling names.
    effective_on: date | None = None
    # Which part is void.
    void_part: str | None = None
    # For a part that is frozen until a final ruling: when someone last looked.
    checked_on: date | None = None
    # Where the ruling was really read, and news reports. For whoever checks this list, never
    # on the site.
    reports: tuple[str, ...] = ()
    # A role such as "site owner", never a name: this file is public.
    confirmed_by: str | None = None
    confirmed_on: date | None = None


# The court's site refuses our connection, so AI read the words in full copies of the rulings.
KNOWN_RULINGS = (
    # חוק-יסוד: השפיטה (תיקון מס' 3)
    KnownRuling(
        2207472, "5658/23", date(2024, 1, 1), Effect.void,
        "העתירות מתקבלות במובן זה שיוכרז על בטלותו של תיקון מס' 3 לחוק-יסוד: השפיטה.",
        "https://supremedecisions.court.gov.il/Home/Download?path=HebrewVerdicts%2F23%2F580%2F056%2Fv31&fileName=23056580.V31&type=2",
        reports=(
            # Page 743.
            "https://www.idi.org.il/media/22483/full-verdict-of-supreme-court-regarding-reasonableness-bill-january-1-2024.pdf",
        ),
    ),
    # חוק שירות ביטחון (תיקון מס' 28 - הוראת שעה), התשפ"ו-2026
    KnownRuling(
        2168881, "41953-07-26", date(2026, 9, 3), Effect.void,
        "הוחלט כאמור בחוות דעתו של המשנה לנשיא נעם סולברג, כי תיקון מס' 28 לחוק שירות בטחון – בּטל.",
        "https://supremedecisions.court.gov.il/Home/Download?path=NetVerdicts%2F2026%2F9%2F3%2F2026-7-41953-14-2&fileName=b8ea408bb864495596d32a1ea7b9b90f&type=4",
        reports=(
            # Page 63.
            "https://www.toledano.co.il/wp-content/uploads/2026/09/ישראל-חופשית.pdf",
        ),
    ),
)


async def apply_rulings(db: AsyncSession, known: Sequence[KnownRuling] | None = None) -> list[int]:
    """Make the database say exactly what the list says. Returns the bills that aren't stored."""
    known = KNOWN_RULINGS if known is None else known
    ids = dict((await db.execute(
        select(Decision.external_id, Decision.id).where(
            Decision.source == DecisionSource.knesset_law, Decision.external_id.in_([str(r.bill) for r in known])
        )
    )).tuples().all())
    stored = {(r.decision_id, r.case_number): r for r in await db.scalars(select(Ruling))}
    missing = []
    for ruling in known:
        id_ = ids.get(str(ruling.bill))
        if id_ is None:
            missing.append(ruling.bill)
            continue
        row = stored.pop((id_, ruling.case_number), None)
        if row is None:
            row = Ruling(decision_id=id_, case_number=ruling.case_number)
            db.add(row)
        for name in ("ruled_on", "effect", "effective_on", "void_part", "checked_on", "quote", "source_url",
                     "confirmed_by", "confirmed_on"):
            setattr(row, name, getattr(ruling, name))
        row.basis = Basis.person if ruling.confirmed_by else Basis.ai
    for row in stored.values():
        await db.delete(row)
    await db.flush()
    return sorted(missing)
