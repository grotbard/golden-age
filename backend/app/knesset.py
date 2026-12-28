"""Imports passed laws from the Knesset's public OData feed."""

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .covered import COVERED, FIRST_COVERED_TERM, is_covered
from .models import ALSO_UNCONFIRMED, Decision, DecisionSource
from .open_questions import mark_open_questions
from .repeals import apply_repeals, queue_reviews
from .rulings import apply_rulings
from .validity import ValidityResult, apply_validity, stop_quoting

log = logging.getLogger(__name__)

ISRAEL = ZoneInfo("Asia/Jerusalem")

STATUS_PASSED = 118  # "התקבלה בקריאה שלישית"
DOCUMENTS = "KNS_DocumentBill"
BILL_PAGE = (
    "https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawBill.aspx"
    "?t=lawsuggestionssearch&lawitemid={id}"
)


class IncompleteFeed(Exception):
    """The feed returned a different number of rows than it said it has."""


# Seconds to wait before each new try. The feed can fail for a minute or two, and that must not
# end a read of all the laws, which takes about 80 pages. The hundreds of small requests for
# votes wait less, or a bad day would last for hours.
SHORT_PAUSES = (2, 4)
LONG_PAUSES = (5, 10, 20, 40)


async def _get(
    client: httpx.AsyncClient, url: str, params: dict | None, pauses: Sequence[float],
) -> httpx.Response:
    """One page. The feed sometimes fails for a moment, so its own errors and a
    lost connection are tried again; a refused request (4xx) never is."""
    for pause in (*pauses, None):
        try:
            response = await client.get(url, params=params)
            if response.status_code < 500 or pause is None:
                response.raise_for_status()
                return response
            problem = f"status {response.status_code}"
        except httpx.TransportError as exc:
            if pause is None:
                raise
            problem = type(exc).__name__
        log.warning("The feed failed (%s), trying again: %s", problem, url)
        client.retried = getattr(client, "retried", 0) + 1
        await asyncio.sleep(pause)


async def read_list(
    client: httpx.AsyncClient, name: str, *, pauses: Sequence[float] = SHORT_PAUSES, **query: str,
) -> list[dict]:
    """Every row of a feed list, which comes in pages of 100."""
    url: str | None = f"{settings.knesset.base_url}/{name}"
    params: dict | None = {f"${key}": value for key, value in query.items()}
    params |= {"$orderby": "Id", "$count": "true"}
    count, rows = None, {}
    while url:
        page = (await _get(client, url, params, pauses)).json()
        if count is None:
            count = int(page["@odata.count"])
        rows |= {row["Id"]: row for row in page["value"]}
        # nextLink already carries the query string.
        url, params = page.get("@odata.nextLink"), None
    if len(rows) != count:
        raise IncompleteFeed(f"{name} {query.get('filter')}: read {len(rows)} rows of {count}")
    return list(rows.values())


async def fetch_passed_bills(client: httpx.AsyncClient, which: str) -> AsyncIterator[dict]:
    """Yield the raw passed bills that `which`, a condition of the feed, finds, each with all of its documents."""
    bills = await read_list(
        client,
        "KNS_Bill",
        pauses=LONG_PAUSES,
        filter=f"StatusID eq {STATUS_PASSED} and ({which})",
        expand=f"{DOCUMENTS}($count=true),KNS_Committee",
    )
    for bill in bills:
        # A nested list also stops at 100 rows, and the link the feed gives for
        # the rest of it is broken (404), so a longer one is read on its own.
        if len(bill[DOCUMENTS]) != int(bill[f"{DOCUMENTS}@odata.count"]):
            bill[DOCUMENTS] = await read_list(client, DOCUMENTS, pauses=LONG_PAUSES, filter=f"BillID eq {bill['Id']}")
        yield bill


def published_at(value: str) -> datetime:
    """A time of exactly midnight stands for a day. For old laws the feed often writes it with
    a summer-time offset that Israel didn't use on that day, which would make it the day before."""
    moment = datetime.fromisoformat(value)
    if moment.time() == time(0):
        moment = moment.replace(tzinfo=ISRAEL)
    return moment.astimezone(timezone.utc)


def feed_day(value: str) -> date:
    """The Israeli day of a date in the feed, such as the start of a role. For a real moment, such as
    a vote or a time of ours, it is `israeli_day`: there midnight is a time like any other."""
    return published_at(value).astimezone(ISRAEL).date()


def to_fields(bill: dict) -> dict:
    published = bill.get("PublicationDate")
    return {
        "title": bill["Name"].strip(),
        "official_summary": (bill.get("SummaryLaw") or "").strip() or None,
        "initiative": bill.get("SubTypeDesc"),
        "committee": (bill.get("KNS_Committee") or {}).get("Name"),
        "term": bill["KnessetNum"],
        "published_at": published_at(published) if published else None,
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


class TooManyMissing(Exception):
    """More laws are gone from the feed than can be true."""


# Of our laws in the part that was read: the covered Knessets together, or one older Knesset.
# More than this at once is a fault of the feed, not news.
MAX_MISSING_SHARE = 0.01
# Some older Knessets passed only a few laws, so there it also takes this many, or all of them.
MISSING_IN_OLDER = 5
# To look for laws that aren't where they were, by id, in one small request.
MOST_LOOKED_FOR = 20
ADDING_LAWS = 4_702_519  # the number of a lock: any, but not the one in sync.py


@dataclass
class LawChanges:
    read: int
    new: list[LawChange] = field(default_factory=list)
    changed: list[LawChange] = field(default_factory=list)
    missing: list[Decision] = field(default_factory=list)
    returned: list[Decision] = field(default_factory=list)


def _part(term: int | None):
    """The laws of one older Knesset, or of all the covered ones."""
    if term is None:
        return COVERED
    return and_(Decision.source == DecisionSource.knesset_law, Decision.term == term)


async def read_laws(client: httpx.AsyncClient, term: int | None = None) -> list[dict]:
    """Every law of one older Knesset, or of all the covered ones."""
    which = f"KnessetNum ge {FIRST_COVERED_TERM}" if term is None else f"KnessetNum eq {term}"
    return [bill async for bill in fetch_passed_bills(client, which)]


async def absent(db: AsyncSession, bills: list[dict], term: int | None = None) -> list[int]:
    """Our laws of this part that aren't in what was read of it."""
    read = {bill["Id"] for bill in bills}
    ours = await db.scalars(select(Decision.external_id).where(_part(term), Decision.missing_since.is_(None)))
    return sorted({int(bill) for bill in ours} - read)


async def read_moved(client: httpx.AsyncClient, absent: list[int]) -> list[dict]:
    """Those of the absent laws that the feed has in another Knesset now: they aren't missing."""
    # So many aren't a few that moved. Without this the limit below stops the import.
    if not absent or len(absent) > MOST_LOOKED_FOR:
        return []
    return [bill async for bill in fetch_passed_bills(client, " or ".join(f"Id eq {bill}" for bill in absent))]


async def one_at_a_time(db: AsyncSession) -> None:
    """Until the caller's transaction ends, nobody else adds laws. So a law that is added by hand
    while an import saves the same one is refused, and never makes the import fail."""
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(select(func.pg_advisory_xact_lock(ADDING_LAWS)))


async def write_laws(db: AsyncSession, bills: list[dict], term: int | None = None) -> LawChanges:
    """Make our laws of one part say what a complete read of it says. No law is ever deleted:
    one that is gone from the feed is marked, and unmarked when it returns."""
    now = datetime.now(timezone.utc)
    read = {str(bill["Id"]) for bill in bills}
    await one_at_a_time(db)
    # Locked, so an analysis that finishes now can't attach to a changed summary. A law that was
    # read can be one we have in another Knesset, or one that was added by hand.
    stored = {law.external_id: law for law in await db.scalars(
        select(Decision)
        .where(Decision.source == DecisionSource.knesset_law, or_(and_(_part(term), Decision.confirmed), Decision.external_id.in_(read)))
        .with_for_update(of=Decision).execution_options(**ALSO_UNCONFIRMED))}
    first_import = not any(law.confirmed and is_covered(law.term) for law in stored.values())
    result = LawChanges(read=len(bills))
    part = [law for law in stored.values()
            if law.confirmed and law.missing_since is None and (is_covered(law.term) if term is None else law.term == term)]
    result.missing = [law for law in part if law.external_id not in read]
    gone = len(result.missing)
    if gone > len(part) * MAX_MISSING_SHARE and (term is None or gone >= MISSING_IN_OLDER or gone == len(part)):
        raise TooManyMissing(f"{gone} of our {len(part)} laws are not in the feed")
    for law in result.missing:
        law.missing_since = now

    for bill in bills:
        external_id, fields = str(bill["Id"]), to_fields(bill)
        law = stored.get(external_id)
        if law is None or not law.confirmed:
            if law is None:
                law = Decision(source=DecisionSource.knesset_law, external_id=external_id)
                db.add(law)
            # One that was added by hand becomes the feed's from here on, and keeps only its tags.
            law.confirmed = True
            for name, value in fields.items():
                setattr(law, name, value)
            # In an empty database nothing is news, and an old law never is.
            law.awaiting_check = not first_import and is_covered(law.term)
            law.found_at = now if law.awaiting_check else None
            result.new.append(LawChange(law, []))
            continue
        if law.missing_since:
            law.missing_since = None
            result.returned.append(law)
        if is_covered(fields["term"]) and not is_covered(law.term):
            # Moved here from an older Knesset, where nobody checks anything.
            law.found_at, law.awaiting_check = now, True
        if change := _update(law, fields):
            result.changed.append(change)
    await db.flush()
    await mark_open_questions(db)
    await stop_quoting(db)
    return result


@dataclass
class ImportResult:
    laws: LawChanges
    # Laws waiting for someone to check whether they repeal another.
    to_review: int
    validity: ValidityResult
    # Bills in app/rulings.py that aren't stored.
    unknown_rulings: list[int]


async def apply_lists(db: AsyncSession) -> tuple[int, ValidityResult]:
    """Copy what people and AI read about the laws. Returns the laws that wait to be read."""
    await apply_repeals(db)
    to_review = await queue_reviews(db)
    validity = await apply_validity(db)
    await mark_open_questions(db, settle=True)
    return to_review, validity


async def import_laws(db: AsyncSession, client: httpx.AsyncClient) -> ImportResult:
    """Everything is saved together, or nothing is."""
    bills = await read_laws(client)
    bills += await read_moved(client, await absent(db, bills))
    laws = await write_laws(db, bills)
    unknown_rulings = await apply_rulings(db)
    to_review, validity = await apply_lists(db)
    await db.commit()
    return ImportResult(laws, to_review, validity, unknown_rulings)
