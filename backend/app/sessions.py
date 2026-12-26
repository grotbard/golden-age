"""Imports when the plenum sat, from the Knesset's feed."""

from itertools import pairwise

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .knesset import read_list
from .models import Decision, KnessetSession
from .votes import israeli_day


class UnexpectedSessions(Exception):
    """The feed contradicts a rule this import relies on."""


async def import_sessions(db: AsyncSession, client: httpx.AsyncClient) -> int:
    """Replace all sessions of every Knesset that has laws in the database."""
    terms = set(await db.scalars(select(Decision.term).distinct())) - {None}
    if not terms:
        raise UnexpectedSessions("there are no laws yet: import the laws first")
    # The feed repeats a session once per "Assembly", with the same dates.
    sessions: dict[tuple[int, int], tuple] = {}
    during = " or ".join(f"KnessetNum eq {term}" for term in sorted(terms))
    for row in await read_list(client, "KNS_KnessetDates", filter=during):
        key = row["KnessetNum"], row["Plenum"]
        end = row["PlenumFinish"]
        dates = israeli_day(row["PlenumStart"]), israeli_day(end) if end else None
        if sessions.setdefault(key, dates) != dates:
            raise UnexpectedSessions(f"session {key} has two sets of dates: {sessions[key]} and {dates}")
    if missing := terms - {term for term, _ in sessions}:
        raise UnexpectedSessions(f"no sessions for Knesset {sorted(missing)}")

    ordered = sorted(sessions.items(), key=lambda s: s[1][0])
    for key, (start, end) in ordered:
        if end and end < start:
            raise UnexpectedSessions(f"session {key} ends before it starts")
    for (key, (_, end)), (following, (start, _)) in pairwise(ordered):
        if end is None or end >= start:
            raise UnexpectedSessions(f"session {key} is not over when {following} starts")

    await db.execute(delete(KnessetSession))
    db.add_all(
        KnessetSession(term=term, number=number, start_date=start, end_date=end)
        for (term, number), (start, end) in ordered
    )
    await db.commit()
    return len(ordered)
