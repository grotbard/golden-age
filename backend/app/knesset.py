"""Imports passed laws from the Knesset's public OData feed."""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .models import Decision, DecisionSource
from .repeals import apply_repeals, queue_reviews
from .validity import ValidityResult, apply_validity

log = logging.getLogger(__name__)

FIRST_TERM = 25
STATUS_PASSED = 118  # "התקבלה בקריאה שלישית"
DOCUMENTS = "KNS_DocumentBill"
BILL_PAGE = (
    "https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawBill.aspx"
    "?t=lawsuggestionssearch&lawitemid={id}"
)


class IncompleteFeed(Exception):
    """The feed returned a different number of rows than it said it has."""


TRIES = 3
FIRST_PAUSE_SECONDS = 2.0


async def _get(client: httpx.AsyncClient, url: str, params: dict | None) -> httpx.Response:
    """One page. The feed sometimes fails for a moment, so its own errors and a
    lost connection are tried again; a refused request (4xx) never is."""
    for attempt in range(1, TRIES + 1):
        try:
            response = await client.get(url, params=params)
            if response.status_code < 500 or attempt == TRIES:
                response.raise_for_status()
                return response
            problem = f"status {response.status_code}"
        except httpx.TransportError as exc:
            if attempt == TRIES:
                raise
            problem = type(exc).__name__
        log.warning("The feed failed (%s), trying again: %s", problem, url)
        await asyncio.sleep(FIRST_PAUSE_SECONDS * 2 ** (attempt - 1))


async def read_list(client: httpx.AsyncClient, name: str, **query: str) -> list[dict]:
    """Every row of a feed list, which comes in pages of 100."""
    url: str | None = f"{settings.knesset.base_url}/{name}"
    params: dict | None = {f"${key}": value for key, value in query.items()}
    params |= {"$orderby": "Id", "$count": "true"}
    count, rows = None, {}
    while url:
        page = (await _get(client, url, params)).json()
        if count is None:
            count = int(page["@odata.count"])
        rows |= {row["Id"]: row for row in page["value"]}
        # nextLink already carries the query string.
        url, params = page.get("@odata.nextLink"), None
    if len(rows) != count:
        raise IncompleteFeed(f"{name} {query.get('filter')}: read {len(rows)} rows of {count}")
    return list(rows.values())


async def fetch_passed_bills(client: httpx.AsyncClient, since: int) -> AsyncIterator[dict]:
    """Yield the raw bills of every Knesset from `since` on, each with all of its documents."""
    bills = await read_list(
        client,
        "KNS_Bill",
        filter=f"KnessetNum ge {since} and StatusID eq {STATUS_PASSED}",
        expand=f"{DOCUMENTS}($count=true),KNS_Committee",
    )
    for bill in bills:
        # A nested list also stops at 100 rows, and the link the feed gives for
        # the rest of it is broken (404), so a longer one is read on its own.
        if len(bill[DOCUMENTS]) != int(bill[f"{DOCUMENTS}@odata.count"]):
            bill[DOCUMENTS] = await read_list(client, DOCUMENTS, filter=f"BillID eq {bill['Id']}")
        yield bill


def to_fields(bill: dict) -> dict:
    published = bill.get("PublicationDate")
    return {
        "title": bill["Name"].strip(),
        "official_summary": (bill.get("SummaryLaw") or "").strip() or None,
        "initiative": bill.get("SubTypeDesc"),
        "committee": (bill.get("KNS_Committee") or {}).get("Name"),
        "term": bill["KnessetNum"],
        "published_at": datetime.fromisoformat(published) if published else None,
        "source_url": BILL_PAGE.format(id=bill["Id"]),
        "documents": [
            {
                "title": doc["GroupTypeDesc"],
                "format": doc["ApplicationDesc"],
                # The feed mixes Windows separators into its URLs.
                "url": doc["FilePath"].replace("\\", "/"),
            }
            for doc in bill.get(DOCUMENTS) or []
            if doc.get("FilePath")
        ],
    }


def clear_analysis(decision: Decision) -> None:
    decision.tags.clear()
    decision.plain_summary = None
    decision.analyzed_at = None
    decision.analysis_model = None
    decision.analysis_version = None
    decision.analysis_partial = False


async def upsert_bill(db: AsyncSession, bill: dict) -> bool:
    """Insert or refresh one law. Returns True when it is new."""
    external_id = str(bill["Id"])
    fields = to_fields(bill)
    decision = await db.scalar(
        select(Decision).where(
            Decision.source == DecisionSource.knesset_law, Decision.external_id == external_id
        )
    )
    if decision is None:
        db.add(Decision(source=DecisionSource.knesset_law, external_id=external_id, **fields))
        return True
    # Tags quote the summary, so a changed summary invalidates them.
    if decision.official_summary != fields["official_summary"]:
        clear_analysis(decision)
    for name, value in fields.items():
        setattr(decision, name, value)
    return False


@dataclass
class ImportResult:
    new: int = 0
    refreshed: int = 0
    # Laws waiting for someone to check whether they repeal another.
    to_review: int = 0
    validity: ValidityResult = field(default_factory=ValidityResult)


async def import_laws(db: AsyncSession, client: httpx.AsyncClient) -> ImportResult:
    """Everything is saved together, or nothing is."""
    result = ImportResult()
    async for bill in fetch_passed_bills(client, FIRST_TERM):
        if await upsert_bill(db, bill):
            result.new += 1
        else:
            result.refreshed += 1
    await db.flush()
    await apply_repeals(db)
    result.to_review = await queue_reviews(db, FIRST_TERM)
    result.validity = await apply_validity(db)
    await db.commit()
    return result
