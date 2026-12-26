"""What the Knesset's own list of laws says became of each: in force, repealed, expired or "נושן".

It is only for laws that are the law itself, not an amendment. The site shows it for older laws,
which nobody here checked. Of the covered ones it is only compared with ours, for the report: our
own repeals, rulings and end dates never change because of it.
"""

import enum
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .covered import is_covered
from .knesset import MAX_MISSING_SHARE, as_utc, published_at, read_list
from .models import Decision, DecisionSource, Effect, OfficialStatus, Scope, StatusRead
from .votes import israeli_day

# The kind of row that joins a law to the bill that created it. The others are amendments.
ORIGINAL = 6012


class Status(str, enum.Enum):
    valid = "valid"
    repealed = "repealed"
    expired = "expired"
    # The feed's word, which it doesn't explain.
    outdated = "outdated"


# By the feed's id, with its words. If either differs, it isn't a status we know.
STATUSES = {
    (6079, "תקף"): Status.valid, (6080, "בטל"): Status.repealed,
    (6081, "פקע"): Status.expired, (6082, "נושן"): Status.outdated,
}
ENDED = {Status.repealed, Status.expired, Status.outdated}


class TooManyStatusesGone(Exception):
    """One of the feed's two lists suddenly lacks many of the rows that we used."""


@dataclass(frozen=True)
class Entry:
    status_id: int
    words: str
    finish_date: date | None


@dataclass
class StatusesRead:
    # {the feed's id of a law: what it says}
    entries: dict[int, Entry]
    # (the bill that created the law, the law)
    pairs: set[tuple[int, int]]


@dataclass(frozen=True)
class Shown:
    status: Status
    finish_date: date | None


async def read_statuses(client: httpx.AsyncClient) -> StatusesRead:
    laws = await read_list(client, "KNS_IsraelLaw")
    bindings = await read_list(client, "KNS_LawBinding", filter=f"BindingType eq {ORIGINAL}")
    return StatusesRead(
        {law["Id"]: Entry(law["LawValidityID"], " ".join((law["LawValidityDesc"] or "").split()),
                          israeli_day(published_at(finish)) if (finish := law["ValidityFinishDate"]) else None) for law in laws},
        {(row["LawID"], row["IsraelLawID"]) for row in bindings if row["BindingType"] == ORIGINAL},
    )


async def write_statuses(db: AsyncSession, read: StatusesRead) -> dict[str, int]:
    """Make the table what the feed says. The caller commits."""
    ours = {int(bill): id_ for id_, bill in await db.execute(
        select(Decision.id, Decision.external_id).where(Decision.source == DecisionSource.knesset_law))}
    bills = {id_: bill for bill, id_ in ours.items()}
    stored = {(row.decision_id, row.entry_id): row for row in await db.scalars(select(OfficialStatus))}
    entries = {entry for _, entry in stored}
    for name, had, gone in (
        ("KNS_LawBinding", len(stored), sum((bills.get(law), entry) not in read.pairs for law, entry in stored)),
        ("KNS_IsraelLaw", len(entries), len(entries - read.entries.keys())),
    ):
        if gone > had * MAX_MISSING_SHARE:
            raise TooManyStatusesGone(f"{gone} of the {had} rows that we used are gone from {name}")

    found = {(ours[bill], entry): read.entries[entry] for bill, entry in read.pairs if bill in ours and entry in read.entries}
    new = changed = 0
    for key, entry in found.items():
        fields = {"status_id": entry.status_id, "words": entry.words, "finish_date": entry.finish_date}
        if (row := stored.get(key)) is None:
            db.add(OfficialStatus(decision_id=key[0], entry_id=key[1], **fields))
            new += 1
        elif any(getattr(row, name) != value for name, value in fields.items()):
            changed += 1
            for name, value in fields.items():
                setattr(row, name, value)
    gone_rows = [row for key, row in stored.items() if key not in found]
    for row in gone_rows:
        await db.delete(row)
    db.add(StatusRead(read_at=datetime.now(timezone.utc)))
    await db.flush()
    return {"laws": len({law for law, _ in found}), "new": new, "changed": changed, "gone": len(gone_rows)}


async def statuses_read_at(db: AsyncSession) -> datetime | None:
    return as_utc(await db.scalar(select(func.max(StatusRead.read_at))))


def contradicts(status: Status, finish: date | None, today: date) -> bool:
    """Whether its own end date says otherwise."""
    return finish is not None and (finish < today if status is Status.valid else status is not Status.outdated and finish > today)


def status_of(rows: list[OfficialStatus], today: date) -> Shown | str | None:
    """What the entries of one law say together, or why they can't be shown. None if there are none."""
    if not rows:
        return None
    known = {STATUSES.get((row.status_id, row.words)) for row in rows}
    if None in known:
        return "a status we don't know: " + ", ".join(sorted({f"{row.status_id} „{row.words}”" for row in rows}))
    if len(known) > 1:
        return "its entries differ: " + ", ".join(sorted({row.words for row in rows}))
    status, finishes = known.pop(), {row.finish_date for row in rows}
    if wrong := [day for day in finishes if contradicts(status, day, today)]:
        return f"„{rows[0].words}”, but its own end date is {wrong[0]}"
    return Shown(status, finishes.pop() if len(finishes) == 1 else None)


async def official_status(db: AsyncSession, law: Decision, today: date) -> Shown | None:
    """For the page of an older law. What we recorded ourselves always comes first."""
    if is_covered(law.term) or law.repeal or law.rulings or law.validity:
        return None
    rows = (await db.scalars(select(OfficialStatus).where(OfficialStatus.decision_id == law.id))).all()
    found = status_of(list(rows), today)
    return found if isinstance(found, Shown) else None


def our_end(law: Decision, today: date) -> tuple[bool, date | None, str]:
    """Whether our own lists say that the whole law ended, its last day if we have one, and in words.
    The same as groupOf in frontend/src/lib/validity.ts."""
    if any(ruling.effect is Effect.void for ruling in law.rulings):
        return True, None, "void by a ruling"
    if law.repeal:
        return True, law.repeal.effective_on, f"repealed on {law.repeal.effective_on}"
    v = law.validity
    if v is None or v.scope is Scope.none:
        return False, None, "no end"
    last = v.extended_until if v.extended_by_id else v.valid_until
    if v.outcome is not None and v.outcome.value.startswith("permanent"):
        return False, None, "made permanent"
    if v.scope is not Scope.whole:
        return False, None, f"a part of it ends, on {last or 'no known day'}"
    if last is None:
        return False, None, "temporary, without a date"
    return last < today, last, f"until {last}"


async def compare(db: AsyncSession, today: date) -> dict[str, list[str]]:
    """For the report: what a person should look at. Changes nothing."""
    by_law: dict[int, list[OfficialStatus]] = defaultdict(list)
    for row in await db.scalars(select(OfficialStatus).order_by(OfficialStatus.entry_id)):
        by_law[row.decision_id].append(row)
    laws = await db.scalars(select(Decision).where(Decision.id.in_(select(OfficialStatus.decision_id))).order_by(Decision.id))
    result: dict[str, list[str]] = {"not_shown": [], "only_feed_ended": [], "only_we_ended": [], "other_day": []}
    for law in laws:
        about, found = f"{law.external_id} · {law.title}", status_of(by_law[law.id], today)
        if isinstance(found, str):
            result["not_shown"].append(f"{about} · {found}")
        rows = by_law[law.id]
        finish = max((row.finish_date for row in rows if row.finish_date), default=None)
        ended, last, ours = our_end(law, today)
        if not is_covered(law.term) and not (law.repeal or law.rulings or law.validity):
            continue  # nobody here checked it, so there is nothing to compare
        known = {STATUSES.get((row.status_id, row.words)) for row in rows}
        feed_ended = bool(known & ENDED) or (finish is not None and finish < today)
        feed = f"the feed: {', '.join(sorted({row.words for row in rows}))}{f', until {finish}' if finish else ''}; ours: {ours}"
        if feed_ended and not ended:
            result["only_feed_ended"].append(f"{about} · {feed}")
        elif ended and not feed_ended:
            result["only_we_ended"].append(f"{about} · {feed}")
        elif finish is not None and finish != last:
            result["other_day"].append(f"{about} · {feed}")
    return result
