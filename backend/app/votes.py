"""Imports how each member voted when a law passed, from the Knesset's feed.

Everything is read and checked first, then written at once. Anything the feed
says that these rules don't cover stops the import: a wrong vote next to a
person's name is worse than none.
"""

import asyncio
from collections import Counter, defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from itertools import combinations

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .feed_lock import asking_the_feed
from .knesset import ISRAEL, as_utc, feed_day, read_list
from .covered import COVERED
from .models import (
    Decision, FactionMembership, FinalVote, Person, ServicePeriod,
    VoteMethod, VoteRecord, VoteResult,
)
from .people import forget_people

SEATS = 120
PARALLEL_REQUESTS = 4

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

CODES = {result: code for code, result in RESULTS.items()}


class UnexpectedVotes(Exception):
    """The feed contradicts a rule this import relies on."""


def israeli_day(value: str | datetime) -> date:
    """The day of a real moment. For a date in the feed it is `feed_day`."""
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


async def _read_members(client: httpx.AsyncClient, terms: list[int]) -> list[Person]:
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
        expand="KNS_Person($select=Id,FirstName,LastName)",
    )
    names: dict[int, tuple[str, str]] = {}
    service, factions = defaultdict(list), defaultdict(list)
    for row in rows:
        id_, person = row["PersonID"], row["KNS_Person"]
        names[id_] = (person["FirstName"].strip(), person["LastName"].strip())
        start = feed_day(row["StartDate"])
        # A period still running has no end in the feed.
        end = feed_day(row["FinishDate"]) if row["FinishDate"] else date.max
        if row["PositionID"] in member_codes:
            service[id_].append(Period(start, end))
        else:
            factions[id_].append(Period(start, end, row["FactionID"], row["FactionName"].strip(), row["KnessetNum"]))

    members = []
    for id_ in service:
        belonged = merge(factions[id_])
        check_factions(id_, belonged)
        first, last = names[id_]
        members.append(Person(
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


def _to_final_vote(vote: dict, rows: list[dict], members: dict[int, Person]) -> FinalVote:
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


@dataclass
class Subject:
    """The laws whose votes are read, and the Knessets they belong to."""

    bills: set[int]
    terms: list[int]


async def stored_subject(db: AsyncSession) -> Subject:
    laws = (await db.execute(select(Decision.external_id, Decision.term).where(COVERED))).tuples().all()
    return Subject({int(bill) for bill, _ in laws}, sorted({term for _, term in laws if term}))


@dataclass
class StoredVote:
    feed_updated_at: datetime | None
    results: dict[int, VoteResult]


async def stored_votes(db: AsyncSession) -> dict[int, StoredVote]:
    """By the feed's vote id."""
    votes = {
        id_: (vote, StoredVote(as_utc(updated), {}))
        for id_, vote, updated in (await db.execute(
            select(FinalVote.id, FinalVote.external_id, FinalVote.feed_updated_at))).tuples()
    }
    for id_, member, result in (await db.execute(
            select(VoteRecord.vote_id, VoteRecord.legislator_id, VoteRecord.result))).tuples():
        votes[id_][1].results[member] = result
    return {vote: stored for vote, stored in votes.values()}


@dataclass
class VotesRead:
    bills: set[int]
    members: dict[int, Person]
    # By bill.
    final: dict[int, FinalVote]
    # Votes whose results changed although the feed gave the vote no new date.
    changed_silently: list[int]


# How many days it takes until the results of every old vote were read again.
ROUND_DAYS = 7


def must_read(vote: dict, stored: StoredVote | None, today: date) -> bool:
    """Whether to ask for a vote's results. Each needs a request of its own, and there are
    hundreds, so of those the feed doesn't call new or changed, a seventh is read each day."""
    if stored is None or vote["Id"] % ROUND_DAYS == today.toordinal() % ROUND_DAYS:
        return True
    updated = _updated(vote)
    # Without a date of ours there is nothing to compare: its turn comes within a week.
    return None not in (updated, stored.feed_updated_at) and updated != stored.feed_updated_at


def _updated(vote: dict) -> datetime | None:
    value = vote.get("LastUpdatedDate")
    return datetime.fromisoformat(value).astimezone(timezone.utc) if value else None


async def read_votes(
    client: httpx.AsyncClient, subject: Subject, stored: dict[int, StoredVote] | None = None,
) -> VotesRead:
    """Read all members and votes. With `stored`, results that needn't be read are taken from there,
    and checked with the others."""
    stored = stored or {}
    members = {m.id: m for m in await _read_members(client, subject.terms)}
    since = min(period.start_date for m in members.values() for period in m.service)
    votes = await _read_final_votes(client, since, subject.bills)
    limit = asyncio.Semaphore(PARALLEL_REQUESTS)
    today = datetime.now(ISRAEL).date()
    asked = {vote["Id"] for vote in votes if must_read(vote, stored.get(vote["Id"]), today)}

    async def results(vote: dict) -> list[dict]:
        if vote["Id"] not in asked:
            return [{"MkId": member, "ResultCode": CODES[result]} for member, result in stored[vote["Id"]].results.items()]
        async with limit:
            return await read_list(client, "KNS_PlenumVoteResult", filter=f"VoteID eq {vote['Id']}")

    reading = [asyncio.create_task(results(vote)) for vote in votes]
    try:
        rows = await asyncio.gather(*reading)
    finally:
        # After one has failed there is no use in asking for the rest.
        for task in reading:
            task.cancel()
    read = VotesRead(subject.bills, members, {}, [])
    for vote, results_ in zip(votes, rows):
        final = read.final[vote["ItemID"]] = _to_final_vote(vote, results_, members)
        ours = stored.get(vote["Id"])
        # Not looked at: the date stays the one that belongs to these results.
        final.feed_updated_at = _updated(vote) if vote["Id"] in asked else ours.feed_updated_at
        if (
            ours and vote["Id"] in asked and ours.feed_updated_at in (None, final.feed_updated_at)
            and {r.legislator_id: r.result for r in final.records} != ours.results
        ):
            read.changed_silently.append(vote["ItemID"])
    return read


async def write_votes(db: AsyncSession, read: VotesRead) -> dict[str, int]:
    """Replace all votes and periods, and update the members in place, so that what else is
    stored about them stays. The caller commits."""
    for table in (VoteRecord, FinalVote, ServicePeriod, FactionMembership):
        await db.execute(delete(table))
    # Loaded at once and kept, so that no merge has to ask for its member.
    stored = (await db.scalars(select(Person).execution_options(populate_existing=True))).all()
    for member in read.members.values():
        await db.merge(member)
    await db.flush()
    del stored
    await forget_people(db)
    now = datetime.now(timezone.utc)
    for law in await db.scalars(select(Decision).where(COVERED)):
        bill = int(law.external_id)
        if bill not in read.bills:
            continue  # imported while we were reading: not checked yet
        law.vote_checked_at = now
        if bill in read.final:
            read.final[bill].decision_id = law.id
            db.add(read.final[bill])
    await db.flush()
    named = [v for v in read.final.values() if v.records]
    return {
        "laws": len(read.bills), "final votes": len(read.final), "recorded by name": len(named),
        "10 or fewer recorded": sum(len(v.records) <= 10 for v in named), "members": len(read.members),
    }


async def import_votes(db: AsyncSession, client: httpx.AsyncClient) -> dict[str, int]:
    """Read every vote again, for every covered Knesset that has laws in the database."""
    subject = await stored_subject(db)
    if not subject.bills:
        raise UnexpectedVotes("there are no laws to find votes for: import the laws first")
    # Reading takes minutes; no transaction stays open meanwhile.
    await db.rollback()
    counts = await write_votes(db, await read_votes(client, subject))
    await db.commit()
    return counts


@asynccontextmanager
async def feed_client() -> AsyncIterator[httpx.AsyncClient]:
    """For everything that the site asks the feed."""
    with asking_the_feed():
        async with httpx.AsyncClient(timeout=settings.knesset.timeout_seconds) as client:
            yield client
