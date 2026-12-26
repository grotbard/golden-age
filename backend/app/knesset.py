"""Imports passed laws from the Knesset's public OData feed."""

import logging
from collections.abc import AsyncIterator
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .models import Decision, DecisionSource

log = logging.getLogger(__name__)

STATUS_PASSED = 118  # "התקבלה בקריאה שלישית"
BILL_PAGE = (
    "https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawBill.aspx"
    "?t=lawsuggestionssearch&lawitemid={id}"
)


async def fetch_passed_bills(client: httpx.AsyncClient, term: int) -> AsyncIterator[dict]:
    """Yield raw bills, following the feed's 100-row pages."""
    url: str | None = f"{settings.knesset.base_url}/KNS_Bill"
    params: dict | None = {
        "$filter": f"KnessetNum eq {term} and StatusID eq {STATUS_PASSED}",
        "$expand": "KNS_DocumentBill,KNS_Committee",
        "$orderby": "Id",
    }
    while url:
        response = await client.get(url, params=params)
        response.raise_for_status()
        page = response.json()
        for bill in page["value"]:
            yield bill
        # nextLink already carries the query string.
        url, params = page.get("@odata.nextLink"), None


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
            for doc in bill.get("KNS_DocumentBill") or []
            if doc.get("FilePath")
        ],
    }


def clear_analysis(decision: Decision) -> None:
    decision.tags.clear()
    decision.plain_summary = None
    decision.analyzed_at = None
    decision.analysis_model = None
    decision.analysis_version = None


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


async def import_term(db: AsyncSession, term: int) -> tuple[int, int]:
    """Returns (new, refreshed)."""
    new = refreshed = 0
    async with httpx.AsyncClient(timeout=settings.knesset.timeout_seconds) as client:
        async for bill in fetch_passed_bills(client, term):
            if await upsert_bill(db, bill):
                new += 1
            else:
                refreshed += 1
    await db.commit()
    return new, refreshed
