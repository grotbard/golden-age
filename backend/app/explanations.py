"""Our own explanations of old laws, for the page of a law that has no official summary.

They aren't summaries of the Knesset and never count as such. They are read from the code
(`old_laws.py`) when a page is shown and aren't stored, so no sync can change them, and neither the
coverage numbers, the search, the AI nor anyone's results ever see them. Once the Knesset publishes
a summary, the page shows that one, and the report of the sync says to take ours out.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Decision, DecisionSource
from .old_laws import OLD_LAWS, Explanation

_NO_SUMMARY = func.coalesce(Decision.official_summary, "") == ""


def explanation_of(law: Decision) -> Explanation | None:
    """For the law's page."""
    if law.source != DecisionSource.knesset_law or law.official_summary:
        return None
    return next((one for one in OLD_LAWS if str(one.bill) == law.external_id), None)


def _listed(*columns):
    return select(*columns).where(
        Decision.source == DecisionSource.knesset_law, Decision.external_id.in_([str(one.bill) for one in OLD_LAWS])
    ).order_by(Decision.id)


async def explained(db: AsyncSession) -> set[int]:
    """The ids of the laws whose page has an explanation of ours."""
    return set(await db.scalars(_listed(Decision.id).where(_NO_SUMMARY)))


async def summary_came(db: AsyncSession) -> list[dict]:
    """For the report: the Knesset has a summary now, so ours isn't shown any more."""
    return [{"bill": int(bill), "title": title}
            for bill, title in await db.execute(_listed(Decision.external_id, Decision.title).where(~_NO_SUMMARY))]


async def explained_but_not_stored(db: AsyncSession) -> list[int]:
    """Bills on the list that we don't have: a mistake in the list."""
    return sorted({one.bill for one in OLD_LAWS} - {int(bill) for bill in await db.scalars(_listed(Decision.external_id))})
