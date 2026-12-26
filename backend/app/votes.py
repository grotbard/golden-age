"""Imports how each member voted when a law passed, from the Knesset's feed.

Everything is read and checked first, then written at once. Anything the feed
says that these rules don't cover stops the import: a wrong vote next to a
person's name is worse than none.
"""

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from itertools import combinations
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .knesset import read_list
from .models import (
    Decision, DecisionSource, FactionMembership, FinalVote, Legislator, ServicePeriod,
    VoteMethod, VoteRecord, VoteResult,
)

SEATS = 120
PARALLEL_REQUESTS = 4
ISRAEL = ZoneInfo("Asia/Jerusalem")

FINAL_VOTE = "לקבל את הצעת החוק בקריאה שלישית"
MEMBER_POSITIONS = {"חבר הכנסת", "חברת הכנסת"}
FACTION_POSITIONS = {"חבר/ת סיעה"}
METHODS = {
    1: VoteMethod.electronic,
    2: VoteMethod.roll_call,
    4: VoteMethod.show_of_hands,  # with counters
    5: VoteMethod.show_of_hands,  # without
}
RESULTS = {
    6: VoteResult.present,
    7: VoteResult.in_favour,
    8: VoteResult.against,
    9: VoteResult.abstained,
}


class UnexpectedVotes(Exception):
    """The feed contradicts a rule this import relies on."""


def israeli_day(value: str | datetime) -> date:
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    # SQLite, which the tests use, drops the zone of the UTC times it stores.
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).astimezone(ISRAEL).date()


@dataclass
class Period:
    start: date
    end: date
    faction_id: int | None = None
    faction_name: str = ""
    term: int = 0


def merge(periods: list[Period]) -> list[Period]:
    """Join overlapping or touching periods of the same faction (or of service).
    A new name for the same faction id is a rename, so the latest one is kept."""
    merged: list[Period] = []
    for period in sorted(periods, key=lambda p: (p.faction_id or 0, p.start, p.end)):
        last = merged[-1] if merged else None
        if last and last.faction_id == period.faction_id and (period.start - last.end).days <= 1:
            last.end = max(last.end, period.end)
            last.faction_name = period.faction_name
        else:
            merged.append(replace(period))
    return sorted(merged, key=lambda p: (p.start, p.end))


def check_factions(legislator_id: int, factions: list[Period]) -> None:
    """Leaving one faction and joining another on the same day is fine."""
    for a, b in combinations(factions, 2):
        if min(a.end, b.end) > max(a.start, b.start):
            raise UnexpectedVotes(
                f"member {legislator_id} is in two factions at once: "
                f"{a.faction_name} {a.start}–{a.end}, {b.faction_name} {b.start}–{b.end}"
            )


def factions_on(day: date, memberships: list[FactionMembership]) -> tuple[
    FactionMembership | None, FactionMembership | None
]:
    """The member's faction that day, and the one they left for it that same day."""
    active = sorted(
        (m for m in memberships if m.start_date <= day <= m.end_date),
        key=lambda m: (m.start_date, m.end_date),
    )
    return (active[-1] if active else None), (active[-2] if len(active) > 1 else None)


def service_on(day: date, service: list[ServicePeriod]) -> str | None:
    """"served", None, or "replaced" on the first or last day of a period: the
    feed gives no hours, so a vote that day may have been held without them."""
    for period in service:
        if period.start_date <= day <= period.end_date:
            return "replaced" if day in (period.start_date, period.end_date) else "served"
    return None


async def _read_members(client: httpx.AsyncClient, terms: list[int]) -> list[Legislator]:
    codes: dict[str, int] = {}
    for position in await read_list(client, "KNS_Position"):
        name = position["Description"].strip()
        if name in MEMBER_POSITIONS | FACTION_POSITIONS:
            if name in codes:
                raise UnexpectedVotes(f"two positions are called {name}")
            codes[name] = position["Id"]
    if missing := (MEMBER_POSITIONS | FACTION_POSITIONS) - codes.keys():
        raise UnexpectedVotes(f"positions missing from the feed: {missing}")
    member_codes = {codes[name] for name in MEMBER_POSITIONS}

    wanted = " or ".join(f"PositionID eq {code}" for code in sorted(codes.values()))
    during = " or ".join(f"KnessetNum eq {term}" for term in terms)
    rows = await read_list(
        client,
        "KNS_PersonToPosition",
        filter=f"({during}) and ({wanted})",
        expand="KNS_Person",
    )
    names: dict[int, tuple[str, str]] = {}
    service, factions = defaultdict(list), defaultdict(list)
    for row in rows:
        id_, person = row["PersonID"], row["KNS_Person"]
        names[id_] = (person["FirstName"].strip(), person["LastName"].strip())
        start = israeli_day(row["StartDate"])
        # A period still running has no end in the feed.
        end = israeli_day(row["FinishDate"]) if row["FinishDate"] else date.max
        if row["PositionID"] in member_codes:
            service[id_].append(Period(start, end))
        else:
            factions[id_].append(Period(start, end, row["FactionID"], row["FactionName"].strip(), row["KnessetNum"]))

    members = []
    for id_ in service:
        belonged = merge(factions[id_])
        check_factions(id_, belonged)
        first, last = names[id_]
        members.append(Legislator(
            id=id_, first_name=first, last_name=last,
            service=[ServicePeriod(start_date=p.start, end_date=p.end) for p in merge(service[id_])],
            factions=[
                FactionMembership(
                    term=p.term, faction_id=p.faction_id, faction_name=p.faction_name,
                    start_date=p.start, end_date=p.end,
                )
                for p in belonged
            ],
        ))
    if not members:
        raise UnexpectedVotes(f"the feed has no members for Knesset {terms}")
    return members


async def _read_final_votes(
    client: httpx.AsyncClient, since: date, bills: set[int]
) -> list[dict]:
    rows = await read_list(
        client,
        "KNS_PlenumVote",
        filter=f"ForOptionDesc eq '{FINAL_VOTE}' and VoteDateTime ge {since}T00:00:00Z",
    )
    # Compared again here, since a database may ignore spaces or case.
    votes = [v for v in rows if v["ForOptionDesc"] == FINAL_VOTE and v["ItemID"] in bills]
    repeated = [bill for bill, n in Counter(v["ItemID"] for v in votes).items() if n > 1]
    if repeated:
        raise UnexpectedVotes(f"more than one final vote for bills {repeated}")
    return votes


def _to_final_vote(vote: dict, rows: list[dict], members: dict[int, Legislator]) -> FinalVote:
    where = f"vote {vote['Id']} of bill {vote['ItemID']}"
    method = METHODS.get(vote["VoteMethodID"])
    if method is None:
        raise UnexpectedVotes(f"{where}: unknown method {vote['VoteMethodDesc']}")
    if bool(rows) == (method is VoteMethod.show_of_hands):
        raise UnexpectedVotes(f"{where}: {len(rows)} members recorded in a vote by {method.value}")
    if len(rows) > SEATS:
        raise UnexpectedVotes(f"{where}: {len(rows)} members recorded")

    # The time of the vote itself: some member rows carry the previous day.
    day = israeli_day(vote["VoteDateTime"])
    records: dict[int, VoteRecord] = {}
    for row in rows:
        id_, result = row["MkId"], RESULTS.get(row["ResultCode"])
        if result is None:
            raise UnexpectedVotes(f"{where}: unknown result {row['ResultCode']} {row['ResultDesc']}")
        if id_ in records:
            raise UnexpectedVotes(f"{where}: member {id_} appears twice")
        member = members.get(id_)
        if member is None or service_on(day, member.service) is None:
            raise UnexpectedVotes(f"{where}: {id_} was not a member on {day}")
        if factions_on(day, member.factions)[0] is None:
            raise UnexpectedVotes(f"{where}: member {id_} had no faction on {day}")
        records[id_] = VoteRecord(legislator_id=id_, result=result)
    return FinalVote(
        external_id=vote["Id"],
        voted_at=datetime.fromisoformat(vote["VoteDateTime"]).astimezone(timezone.utc),
        method=method,
        records=list(records.values()),
    )


async def import_votes(db: AsyncSession, client: httpx.AsyncClient) -> dict[str, int]:
    """Replace all members and votes with what the feed says now, for every
    Knesset that has laws in the database."""
    imported = select(Decision).where(Decision.source == DecisionSource.knesset_law)
    laws = (await db.scalars(imported)).all()
    if not laws:
        raise UnexpectedVotes("there are no laws to find votes for: import the laws first")
    bills = {int(law.external_id) for law in laws}
    terms = sorted({law.term for law in laws})
    # Reading takes minutes; no transaction stays open meanwhile.
    await db.rollback()

    members = {m.id: m for m in await _read_members(client, terms)}
    since = min(period.start_date for m in members.values() for period in m.service)
    votes = await _read_final_votes(client, since, bills)
    limit = asyncio.Semaphore(PARALLEL_REQUESTS)

    async def results(vote: dict) -> list[dict]:
        async with limit:
            return await read_list(client, "KNS_PlenumVoteResult", filter=f"VoteID eq {vote['Id']}")

    rows = await asyncio.gather(*(results(vote) for vote in votes))
    final = {v["ItemID"]: _to_final_vote(v, r, members) for v, r in zip(votes, rows)}

    for table in (VoteRecord, FinalVote, ServicePeriod, FactionMembership, Legislator):
        await db.execute(delete(table))
    db.add_all(members.values())
    await db.flush()
    now = datetime.now(timezone.utc)
    for law in await db.scalars(imported):
        bill = int(law.external_id)
        if bill not in bills:
            continue  # imported while we were reading: not checked yet
        law.vote_checked_at = now
        if bill in final:
            final[bill].decision_id = law.id
            db.add(final[bill])
    await db.commit()
    named = [v for v in final.values() if v.records]
    return {
        "laws": len(bills), "final votes": len(final), "recorded by name": len(named),
        "10 or fewer recorded": sum(len(v.records) <= 10 for v in named), "members": len(members),
    }


def feed_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=settings.knesset.timeout_seconds)
