"""Reads the laws of the Knessets before the covered ones, one Knesset at a time.

Each is read, compared and saved on its own, so a failure costs only that one, and none of
this can delay the newer laws. A daily run takes a few and gets to all of them in a week.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .covered import FIRST_COVERED_TERM
from .db import DatabaseHandler
from .knesset import IncompleteFeed, LawChange, absent, as_utc, read_laws, read_moved, write_laws
from .models import OlderRead

log = logging.getLogger("golden-age.sync")

OLDER_TERMS = range(1, FIRST_COVERED_TERM)
A_DAY = 4
SAME_DAY = timedelta(hours=18)
DAILY_LIMIT_SECONDS = 20 * 60
# After this long without a successful read, a Knesset comes first in the report.
LATE_AFTER = timedelta(days=14)
# How many laws a report names. It counts the others.
NAMED = 20


@dataclass
class OlderResult:
    # {Knesset: its number of laws in the feed}
    read: dict[int, int] = field(default_factory=dict)
    new: list[LawChange] = field(default_factory=list)
    changed: list[LawChange] = field(default_factory=list)
    missing: list[int] = field(default_factory=list)
    returned: list[int] = field(default_factory=list)
    failed: dict[int, str] = field(default_factory=dict)

    def report(self) -> dict:
        return {
            "read": [{"term": term, "laws": laws} for term, laws in self.read.items()],
            "new": len(self.new), "changed": len(self.changed),
            "missing": self.missing, "returned": self.returned,
            "some": [{"bill": int(c.law.external_id), "title": c.law.title} for c in (self.new + self.changed)[:NAMED]],
        }


async def _reads(db: AsyncSession) -> dict[int, OlderRead]:
    return {row.term: row for row in await db.scalars(select(OlderRead))}


def _oldest_first(reads: dict[int, OlderRead], terms: list[int]) -> list[int]:
    """Those that were never read come first, and of them the newer Knessets."""
    never = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(terms, key=lambda t: (as_utc(reads[t].read_at) if t in reads and reads[t].read_at else never, -t))


async def due_today(db: AsyncSession) -> list[int]:
    """The few whose last read is the oldest, and after them all that failed the last time:
    those that keep failing must not take the place of the others."""
    reads = await _reads(db)
    # A run that fails is repeated within hours, and that must not read the older laws again and again.
    today = datetime.now(timezone.utc) - SAME_DAY
    done = sum(row.read_at is not None and as_utc(row.read_at) > today for row in reads.values())
    if done >= A_DAY:
        return []
    failing = [term for term in OLDER_TERMS if term in reads and reads[term].failing_since]
    others = [term for term in OLDER_TERMS if term not in failing]
    return _oldest_first(reads, others)[:A_DAY - done] + _oldest_first(reads, failing)


async def due_in_a_row(db: AsyncSession) -> list[int]:
    """All that weren't read in the last day, so a command that was stopped goes on from there."""
    reads = await _reads(db)
    recent = datetime.now(timezone.utc) - timedelta(days=1)
    return _oldest_first(reads, [
        term for term in OLDER_TERMS
        if term not in reads or not reads[term].read_at or reads[term].failing_since or as_utc(reads[term].read_at) < recent
    ])


async def _record(handler: DatabaseHandler, term: int, error: str | None) -> None:
    now = datetime.now(timezone.utc)
    async with handler.session() as db:
        row = await db.get(OlderRead, term)
        if row is None:
            row = OlderRead(term=term)
            db.add(row)
        row.error = error
        if error is None:
            row.read_at, row.failing_since = now, None
        else:
            row.failing_since = row.failing_since or now
        await db.commit()


async def read_older(
    handler: DatabaseHandler, client: httpx.AsyncClient, terms: list[int], limit_seconds: float | None,
) -> OlderResult:
    result = OlderResult()
    until = None if limit_seconds is None else asyncio.get_running_loop().time() + limit_seconds
    for term in terms:
        refused = False
        try:
            async with asyncio.timeout_at(until):
                bills = await read_laws(client, term)
                if not bills:
                    raise IncompleteFeed("the feed has no laws of this Knesset, and every one passed some")
                async with handler.session() as db:
                    gone = await absent(db, bills, term)
                bills += await read_moved(client, gone)
                async with handler.session() as db:
                    changes = await write_laws(db, bills, term)
                    await db.commit()
        except Exception as exc:  # noqa: BLE001 - recorded, and the other Knessets go on
            timed_out = until is not None and asyncio.get_running_loop().time() >= until
            refused = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500
            said = "the time for today was up" if timed_out else f"{type(exc).__name__}: {exc}"[:1000]
            log.warning("Sync: Knesset %s failed: %s", term, said)
            result.failed[term] = said
            await _record(handler, term, said)
            if timed_out or refused:
                # A feed that refuses us is not asked again and again.
                break
            continue
        await _record(handler, term, None)
        result.read[term] = changes.read
        result.new += changes.new
        result.changed += changes.changed
        result.missing += [int(law.external_id) for law in changes.missing]
        result.returned += [int(law.external_id) for law in changes.returned]
        log.info("Sync: Knesset %s: %s laws, %s new, %s changed", term, changes.read, len(changes.new), len(changes.changed))
    return result


async def not_read(db: AsyncSession) -> dict:
    """For the report: which Knessets are late or failing, and since when."""
    reads, now = await _reads(db), datetime.now(timezone.utc)

    def about(term: int) -> dict:
        row = reads[term]
        return {"term": term, "read": row.read_at and as_utc(row.read_at).date().isoformat(),
                "failing_since": row.failing_since and as_utc(row.failing_since).date().isoformat(), "why": row.error}

    late = [term for term, row in reads.items() if now - as_utc(row.read_at or row.failing_since) > LATE_AFTER]
    return {
        "late": [about(term) for term in sorted(late)],
        "failing": [about(term) for term, row in sorted(reads.items()) if row.failing_since and term not in late],
        "never": [term for term in OLDER_TERMS if term not in reads],
    }
