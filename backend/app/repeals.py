"""Which laws were repealed, and by which law.

The feed doesn't say, so this list is kept by hand from the published texts.
The import copies it to the database. A title never sets a repeal by itself:
it only puts a law on the list of laws to read (`repeal_reviews`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .covered import COVERED, FIRST_COVERED_TERM
from .models import Basis, Decision, DecisionSource, Repeal, RepealReview


@dataclass(frozen=True)
class KnownRepeal:
    """Both laws by their bill id in the Knesset's feed."""

    repealed: int
    repealing: int
    effective_on: date
    source_url: str
    note: str = ""
    # The repealed law had not come into force yet.
    before_start: bool = False
    # Filled only when a person has read the published text: a role such as
    # "site owner", never a name or an address, since this file is public.
    confirmed_by: str | None = None
    confirmed_on: date | None = None
    # News reports that AI compared the repeal with. For whoever checks this list: the site
    # says that it was done and never links to them.
    reports: tuple[str, ...] = ()

    @property
    def basis(self) -> Basis:
        return Basis.person if self.confirmed_by else Basis.ai_checked if self.reports else Basis.ai


KNOWN_REPEALS = (
    # חוק-יסוד: השפיטה (תיקון מס' 4)
    KnownRepeal(
        repealed=2201200, repealing=2245672, effective_on=date(2026, 12, 13),
        source_url="https://fs.knesset.gov.il/26/law/26_lsr_17014982.pdf",
        note="Section 2 restores the wording from before the repealed law.",
        reports=("https://www.davar1.co.il/711549/", "https://www.inn.co.il/news/712719"),
    ),
    # חוק בתי המשפט (תיקון מס' 105), התשפ"ה-2025
    KnownRepeal(
        repealed=2201202, repealing=2245641, effective_on=date(2026, 12, 13),
        source_url="https://fs.knesset.gov.il/26/law/26_lsr_17014904.pdf",
        note="Section 2 restores the wording from before the repealed law.",
        reports=("https://www.davar1.co.il/711549/", "https://www.inn.co.il/news/712719"),
    ),
    # חוק היועץ המשפטי לממשלה (חוות דעת, ייצוג ופיקוח), התשפ"ו–2026
    KnownRepeal(
        repealed=2197909, repealing=2245597, effective_on=date(2026, 12, 16),
        source_url="https://fs.knesset.gov.il/26/law/26_lsr_17296884.pdf",
        reports=("https://www.zman.co.il/live/750202/", "https://www.israelhayom.co.il/news/politics/article/22067982"),
        before_start=True,  # it was to start on 1 January 2027
    ),
    # חוק התקשורת (שידורים), התשפ"ו-2026
    KnownRepeal(
        repealed=1042100, repealing=2245767, effective_on=date(2026, 7, 28),
        source_url="https://fs.knesset.gov.il/26/law/26_lsr_17211889.pdf",
        note="Section 2 applies the repeal from the day the repealed law was published.",
        reports=("https://www.ynet.co.il/news/article/rynswiewmg", "https://www.inn.co.il/news/713406"),
    ),
)

# Queued laws that a person read and found to repeal no whole law: {bill id: what they found}.
REVIEWED_WITHOUT_REPEAL: dict[int, str] = {}

REPEAL_WORD = "ביטול"


class InvalidRepeal(Exception):
    """The list above doesn't fit the laws in the database."""


async def apply_repeals(db: AsyncSession, known: Sequence[KnownRepeal] | None = None) -> None:
    """Make the database say exactly what the list says."""
    known = KNOWN_REPEALS if known is None else known
    bills = {str(bill) for r in known for bill in (r.repealed, r.repealing)}
    ids = dict((await db.execute(
        select(Decision.external_id, Decision.id).where(
            Decision.source == DecisionSource.knesset_law, Decision.external_id.in_(bills)
        )
    )).tuples().all())
    if missing := sorted(bills - ids.keys()):
        raise InvalidRepeal(f"bills in app/repeals.py that are not stored: {missing}")

    stored = {r.decision_id: r for r in await db.scalars(select(Repeal))}
    for repeal in known:
        # The site would say "repealed" before it is true.
        if repeal.effective_on > date.today():
            raise InvalidRepeal(f"the repeal of bill {repeal.repealed} does not apply yet")
        row = stored.pop(ids[str(repeal.repealed)], None)
        if row is None:
            row = Repeal(decision_id=ids[str(repeal.repealed)])
            db.add(row)
        row.repealing_id = ids[str(repeal.repealing)]
        row.effective_on = repeal.effective_on
        row.source_url = repeal.source_url
        row.note = repeal.note
        row.before_start = repeal.before_start
        row.basis = repeal.basis
        row.confirmed_by = repeal.confirmed_by
        row.confirmed_on = repeal.confirmed_on
    for row in stored.values():
        await db.delete(row)
    await db.flush()


async def queue_reviews(db: AsyncSession) -> int:
    """Queue every covered law that might repeal another, once. Returns how many wait."""
    queued = {r.decision_id: r for r in await db.scalars(select(RepealReview))}
    suspects = await db.execute(
        select(Decision.id, Decision.external_id, Decision.title).where(
            COVERED,
            or_(Decision.title.contains(REPEAL_WORD), Decision.term > FIRST_COVERED_TERM),
        )
    )
    confirmed = set(await db.scalars(
        select(Repeal.repealing_id).where(Repeal.basis == Basis.person)
    ))
    for id_, bill, title in suspects:
        review = queued.get(id_)
        if review is None:
            reason = "title" if REPEAL_WORD in title else "new Knesset"
            review = RepealReview(decision_id=id_, reason=reason)
            db.add(review)
        outcome = "repeals" if id_ in confirmed else REVIEWED_WITHOUT_REPEAL.get(int(bill))
        if outcome != review.outcome:
            review.outcome = outcome
            review.resolved_at = datetime.now(timezone.utc) if outcome else None
    await db.flush()
    return await db.scalar(
        select(func.count()).select_from(RepealReview).where(RepealReview.resolved_at.is_(None))
    )
