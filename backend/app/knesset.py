"""Imports passed laws from the Knesset's public OData feed."""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .models import Decision, DecisionSource
from .open_questions import mark_open_questions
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
        client.retried = getattr(client, "retried", 0) + 1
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
        "published_at": datetime.fromisoformat(published).astimezone(timezone.utc) if published else None,
        "source_url": BILL_PAGE.format(id=bill["Id"]),
        "documents": [
            {
                "title": doc["GroupTypeDesc"],
                "format": doc["ApplicationDesc"],
                # The feed mixes Windows separators into its URLs.
                "url": doc["FilePath"].replace("\\", "/"),
            }
            # In a fixed order, so the same documents never look like a change.
            for doc in sorted(bill.get(DOCUMENTS) or [], key=lambda doc: doc.get("Id", 0))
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


def as_utc(value):
    # SQLite, which the tests use, drops the zone of the UTC times it stores.
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@dataclass
class LawChange:
    """One law that an import added or changed."""

    law: Decision
    # The names of the fields that changed. Empty for a new law.
    fields: list[str]
    analysis_removed: bool = False


def _update(law: Decision, fields: dict) -> LawChange | None:
    changed = [name for name, value in fields.items() if as_utc(getattr(law, name)) != value]
    # Tags quote the summary, so a changed summary invalidates them.
    removed = "official_summary" in changed and law.analyzed_at is not None
    if "official_summary" in changed:
        clear_analysis(law)
    for name in changed:
        setattr(law, name, fields[name])
    return LawChange(law, changed, removed) if changed else None


async def upsert_bill(db: AsyncSession, bill: dict) -> bool:
    """Insert or refresh one law. Returns True when it is new."""
    external_id, fields = str(bill["Id"]), to_fields(bill)
    law = await db.scalar(select(Decision).where(
        Decision.source == DecisionSource.knesset_law, Decision.external_id == external_id))
    if law is None:
        db.add(Decision(source=DecisionSource.knesset_law, external_id=external_id, **fields))
        return True
    _update(law, fields)
    return False


class TooManyMissing(Exception):
    """More laws are gone from the feed than can be true."""


# Of our laws. More than this at once is a fault of the feed, not news.
MAX_MISSING_SHARE = 0.01


@dataclass
class LawChanges:
    read: int
    new: list[LawChange] = field(default_factory=list)
    changed: list[LawChange] = field(default_factory=list)
    missing: list[Decision] = field(default_factory=list)
    returned: list[Decision] = field(default_factory=list)


async def write_laws(db: AsyncSession, bills: list[dict]) -> LawChanges:
    """Make our laws say what a complete read of the feed says. No law is ever deleted:
    one that is gone from the feed is marked, and unmarked when it returns."""
    now = datetime.now(timezone.utc)
    # Locked, so an analysis that finishes now can't attach to a changed summary.
    stored = {law.external_id: law for law in await db.scalars(
        select(Decision).where(Decision.source == DecisionSource.knesset_law).with_for_update(of=Decision))}
    result, first_import = LawChanges(read=len(bills)), not stored
    read = {str(bill["Id"]) for bill in bills}
    present = [law for law in stored.values() if law.missing_since is None]
    result.missing = [law for law in present if law.external_id not in read]
    if len(result.missing) > len(present) * MAX_MISSING_SHARE:
        raise TooManyMissing(f"{len(result.missing)} of our {len(present)} laws are not in the feed")
    for law in result.missing:
        law.missing_since = now

    for bill in bills:
        external_id, fields = str(bill["Id"]), to_fields(bill)
        law = stored.get(external_id)
        if law is None:
            law = Decision(source=DecisionSource.knesset_law, external_id=external_id, **fields)
            # In an empty database nothing is news.
            if not first_import:
                law.found_at, law.awaiting_check = now, True
            db.add(law)
            result.new.append(LawChange(law, []))
            continue
        if law.missing_since:
            law.missing_since = None
            result.returned.append(law)
        if change := _update(law, fields):
            result.changed.append(change)
    await db.flush()
    await mark_open_questions(db)
    return result


@dataclass
class ImportResult:
    laws: LawChanges
    # Laws waiting for someone to check whether they repeal another.
    to_review: int
    validity: ValidityResult


async def apply_lists(db: AsyncSession) -> tuple[int, ValidityResult]:
    """Copy what people and AI read about the laws. Returns the laws that wait to be read."""
    await apply_repeals(db)
    to_review = await queue_reviews(db, FIRST_TERM)
    validity = await apply_validity(db)
    await mark_open_questions(db, settle=True)
    return to_review, validity


async def import_laws(db: AsyncSession, client: httpx.AsyncClient) -> ImportResult:
    """Everything is saved together, or nothing is."""
    laws = await write_laws(db, await read_laws(client))
    to_review, validity = await apply_lists(db)
    await db.commit()
    return ImportResult(laws, to_review, validity)


async def read_laws(client: httpx.AsyncClient) -> list[dict]:
    return [bill async for bill in fetch_passed_bills(client, FIRST_TERM)]
