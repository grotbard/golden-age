"""The numbers of the trends page.

Every number is a set of laws, defined once here. The chart shows the size of
the set and its list shows the set itself, so the two can't differ.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from itertools import pairwise

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Decision, DecisionSource, FinalVote, KnessetSession
from .schemas import MonthBar, Measure, PaceChart, Period, TrendsOut
from .validity import MONTHS
from .votes import israeli_day

DAY = timedelta(days=1)


def _hebrew(count: int) -> str:
    return "חוק אחד" if count == 1 else f"{count} חוקים"


def _month_name(first: date) -> str:
    return f"{MONTHS[first.month - 1]} {first.year}"


def _next_month(first: date) -> date:
    return (first + 31 * DAY).replace(day=1)


def recesses(sessions: Iterable[KnessetSession], as_of: date) -> list[Period]:
    """The days between sessions, up to the day of the data."""
    ordered = sorted(sessions, key=lambda s: s.start_date)
    gaps = [(a.end_date + DAY, b.start_date - DAY) for a, b in pairwise(ordered) if a.end_date]
    if ordered and ordered[-1].end_date:
        gaps.append((ordered[-1].end_date + DAY, as_of))
    return [Period(start=start, end=min(end, as_of)) for start, end in gaps if start <= min(end, as_of)]


def pace(voted: dict[int, date], unvoted: list[int], sessions: list[KnessetSession], as_of: date) -> PaceChart:
    """Laws by the month of their final vote."""
    by_month: dict[date, list[int]] = defaultdict(list)
    for law, day in voted.items():
        by_month[day.replace(day=1)].append(law)
    away = recesses(sessions, as_of)
    first = min([s.start_date for s in sessions] + list(voted.values()))

    bars, month = [], first.replace(day=1)
    while month <= as_of:
        following = _next_month(month)
        last = min(following - DAY, as_of)
        inside = [r for r in away if r.start <= last and r.end >= month]
        bars.append(MonthBar(
            key=f"{month:%Y-%m}",
            label=_month_name(month),
            list_title=f"החוקים שעברו בהצבעה הסופית ב{_month_name(month)}",
            laws=sorted(by_month[month], key=lambda law: (voted[law], law), reverse=True),
            term=max((s for s in sessions if s.start_date <= last), key=lambda s: s.start_date, default=sessions[0]).term,
            partial=as_of < following - DAY,
            recess="whole" if any(r.start <= month and r.end >= last for r in inside) else "part" if inside else None,
        ))
        month = following

    most = max(bar.count for bar in bars)
    busiest = " וב".join(bar.label for bar in bars if bar.count == most)
    return PaceChart(
        key="pace",
        title=f"החודש העמוס ביותר: {_hebrew(most)} ב{busiest}",
        definition="מספר החוקים בכל חודש, לפי תאריך ההצבעה הסופית בכנסת ולא לפי תאריך הפרסום.",
        source="המאגר הפתוח של הכנסת",
        period=Period(start=first, end=as_of),
        bars=bars,
        recesses=away,
        left_out=Measure(
            key="no-vote", label="אין הצבעה סופית במאגר",
            list_title="חוקים שאין להם הצבעה סופית במאגר של הכנסת", laws=sorted(unvoted, reverse=True),
        ),
    )


async def trends(db: AsyncSession) -> TrendsOut:
    rows = (await db.execute(
        select(Decision.id, Decision.vote_checked_at, FinalVote.voted_at)
        .outerjoin(FinalVote)
        .where(Decision.source == DecisionSource.knesset_law)
    )).all()
    sessions = list(await db.scalars(select(KnessetSession)))
    # A law that was never looked up says nothing about its vote.
    checked = [row for row in rows if row.vote_checked_at]
    if not checked or not sessions:
        return TrendsOut(as_of=None, voted_on={}, charts=[])
    as_of = israeli_day(max(row.vote_checked_at for row in checked))
    voted = {row.id: israeli_day(row.voted_at) for row in checked if row.voted_at}
    unvoted = [row.id for row in checked if not row.voted_at]
    return TrendsOut(as_of=as_of, voted_on=voted, charts=[pace(voted, unvoted, sessions, as_of)])
