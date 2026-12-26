"""Counts private bills and what became of them, from the Knesset's feed."""

from collections import defaultdict
from datetime import datetime, timezone

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .knesset import STATUS_PASSED, read_list
from .covered import COVERED
from .models import BillCounts, Decision

PRIVATE = 54
PRIVATE_NAME = "פרטית"


class UnexpectedBills(Exception):
    """The feed contradicts a rule these counts rely on."""


def merged_into(bill: int, targets: set[int], unions: dict[int, set[int]]) -> bool:
    """Whether the bill was merged into one of `targets`, directly or through other bills."""
    seen, waiting = {bill}, [bill]
    while waiting:
        for main in unions.get(waiting.pop(), ()):
            if main in targets:
                return True
            if main not in seen:
                seen.add(main)
                waiting.append(main)
    return False


async def read_bill_counts(client: httpx.AsyncClient, terms: list[int]) -> list[BillCounts]:
    """The counts of these Knessets, given in order."""
    # A bill can be merged into one of another Knesset, so passed ones are looked for in all of them.
    passed = {row["Id"] for row in await read_list(
        client, "KNS_Bill", filter=f"KnessetNum ge {terms[0]} and StatusID eq {STATUS_PASSED}", select="Id")}
    unions: dict[int, set[int]] = defaultdict(set)
    for row in await read_list(client, "KNS_BillUnion"):
        unions[row["UnionBillID"]].add(row["MainBillID"])

    counts = []
    for term in terms:
        wanted = f"KnessetNum eq {term} and SubTypeID eq {PRIVATE}"
        rows = await read_list(client, "KNS_Bill", filter=wanted, select="Id,SubTypeDesc")
        if other := {row["SubTypeDesc"] for row in rows} - {PRIVATE_NAME}:
            raise UnexpectedBills(f"type {PRIVATE} is not only private bills: {other}")
        bills = {row["Id"] for row in rows}
        own, merged = bills & passed, bills & unions.keys()
        if both := own & merged:
            raise UnexpectedBills(f"both passed and merged: {sorted(both)}")
        counts.append(BillCounts(
            term=term, submitted=len(bills), passed=len(own), merged=len(merged),
            merged_into_passed=sum(merged_into(bill, passed, unions) for bill in merged),
            source_url=str(httpx.URL(
                f"{settings.knesset.base_url}/KNS_Bill",
                params={"$filter": wanted, "$count": "true", "$top": "1"},
            )),
            checked_at=datetime.now(timezone.utc),
        ))
    return counts


async def write_bill_counts(db: AsyncSession, counts: list[BillCounts]) -> None:
    """Replace all counts. The caller commits."""
    await db.execute(delete(BillCounts))
    db.add_all(counts)
    await db.flush()


async def import_bill_counts(db: AsyncSession, client: httpx.AsyncClient) -> list[BillCounts]:
    """For every covered Knesset that has laws in the database."""
    terms = sorted(set(await db.scalars(select(Decision.term).where(COVERED).distinct())))
    if not terms:
        raise UnexpectedBills("there are no laws yet: import the laws first")
    # Reading takes minutes; no transaction stays open meanwhile.
    await db.rollback()
    counts = await read_bill_counts(client, terms)
    await write_bill_counts(db, counts)
    await db.commit()
    return counts
