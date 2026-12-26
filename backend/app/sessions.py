"""Imports when the plenum sat, from the Knesset's feed."""

from itertools import pairwise

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .knesset import read_list
from .covered import COVERED
from .models import Decision, KnessetSession
from .votes import israeli_day


class UnexpectedSessions(Exception):
    """The feed contradicts a rule this import relies on."""


async def read_sessions(client: httpx.AsyncClient, terms: set[int]) -> list[KnessetSession]:
    """Every session of these Knessets."""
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

    return [
        KnessetSession(term=term, number=number, start_date=start, end_date=end)
        for (term, number), (start, end) in ordered
    ]


async def write_sessions(db: AsyncSession, sessions: list[KnessetSession]) -> None:
    """Replace all sessions. The caller commits."""
    await db.execute(delete(KnessetSession))
    db.add_all(sessions)
    await db.flush()


async def import_sessions(db: AsyncSession, client: httpx.AsyncClient) -> int:
    """For every covered Knesset that has laws in the database."""
    terms = set(await db.scalars(select(Decision.term).where(COVERED).distinct()))
    if not terms:
        raise UnexpectedSessions("there are no laws yet: import the laws first")
    sessions = await read_sessions(client, terms)
    await write_sessions(db, sessions)
    await db.commit()
    return len(sessions)
