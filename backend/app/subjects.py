"""What each law is about, by the Knesset's own subjects, for the coloured tags.

The Knesset gives subjects to its principal laws. A law of ours gets those of the principal law
that it sets or amends directly, never of one that it changes in passing. They are stored as the
feed gives them, and `domains.topics` groups them into our eight tags here, so a change in the grouping
needs no new read. They have nothing to do with the political axes and change no result.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy import delete, func, insert, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from .domains import GROUP_OF, MOST_DOMAINS, NO_GROUP, all_topics, topics
from .knesset import MAX_MISSING_SHARE, as_utc, read_list
from .models import Decision, DecisionSource, DecisionSubject, SubjectRead

# KNS_LawBinding: the bill sets this law, or amends it directly. 6011, "עקיף", is in passing.
SETS, AMENDS_DIRECTLY = 6012, 6010


class TooManySubjectsGone(Exception):
    """The feed suddenly lacks many of the rows that we used."""


@dataclass
class SubjectsRead:
    # {the feed's id of a principal law: its subjects}
    laws: dict[int, set[str]]
    # (the bill, the principal law it sets or amends directly)
    pairs: set[tuple[int, int]]


async def read_subjects(client: httpx.AsyncClient) -> SubjectsRead:
    # The feed spells it so.
    rows = await read_list(client, "KNS_IsraelLawClassificiation")
    bindings = await read_list(client, "KNS_LawBinding", filter=f"BindingType eq {SETS} or AmendmentType eq {AMENDS_DIRECTLY}")
    laws: dict[int, set[str]] = defaultdict(set)
    for row in rows:
        laws[row["IsraelLawID"]].add(" ".join(row["ClassificiationDesc"].split()))
    return SubjectsRead(dict(laws), {
        (row["LawID"], row["IsraelLawID"]) for row in bindings
        if row["BindingType"] == SETS or row["AmendmentType"] == AMENDS_DIRECTLY})


async def write_subjects(db: AsyncSession, read: SubjectsRead) -> dict:
    """Make the table what the feed says. The caller commits."""
    ours = {int(bill): id_ for id_, bill in await db.execute(
        select(Decision.id, Decision.external_id).where(Decision.source == DecisionSource.knesset_law))}
    found = {(ours[bill], subject) for bill, law in read.pairs if bill in ours for subject in read.laws.get(law, ())}
    stored = {(law, subject) for law, subject in await db.execute(select(DecisionSubject.decision_id, DecisionSubject.subject))}
    gone, new = stored - found, found - stored
    if len(gone) > len(stored) * MAX_MISSING_SHARE:
        raise TooManySubjectsGone(f"{len(gone)} of the {len(stored)} subjects that laws had are gone from the feed")
    for some in _parts(sorted(gone)):
        await db.execute(delete(DecisionSubject).where(tuple_(DecisionSubject.decision_id, DecisionSubject.subject).in_(some)))
    for some in _parts(sorted(new)):
        await db.execute(insert(DecisionSubject), [{"decision_id": law, "subject": subject} for law, subject in some])
    db.add(SubjectRead(read_at=datetime.now(timezone.utc)))
    await db.flush()

    of: dict[int, set[str]] = defaultdict(set)
    for law, subject in found:
        of[law].add(subject)
    bills = {id_: bill for bill, id_ in ours.items()}
    return {
        "laws": sum(bool(topics(subjects)) for subjects in of.values()), "new": len(new), "gone": len(gone),
        "unknown": sorted({subject for subjects in read.laws.values() for subject in subjects} - GROUP_OF.keys() - NO_GROUP),
        # By bill number. They get no tag, since so many say nothing.
        "too_many": sorted(bills[law] for law, subjects in of.items() if len(all_topics(subjects)) > MOST_DOMAINS),
    }


def _parts(rows: list, size: int = 1000) -> Iterable[list]:
    return (rows[at:at + size] for at in range(0, len(rows), size))


async def subjects_read_at(db: AsyncSession) -> datetime | None:
    return as_utc(await db.scalar(select(func.max(SubjectRead.read_at))))
