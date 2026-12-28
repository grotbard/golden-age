"""Turns the stored rows into what a person reads: rows of one role in a row become one period.

The feed starts new rows whenever the Knesset changes, also for a minister who simply goes on.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import pairwise

from .covered import FIRST_COVERED_DAY, FIRST_COVERED_TERM
from .models import Committee, Ministry, Role, RoleKind
from .role_corrections import ends_at_the_latest, without_ministry
from .roles import HEADS, IN_COMMITTEE, MINISTERS

ORDER = {kind: place for place, kind in enumerate(RoleKind)}
# The feed's types. The arrangements committee is a special one.
COMMITTEE_ORDER = {"ועדה ראשית": 0, "ועדת הכנסת": 0, "ועדה מיוחדת": 1, "ועדה משותפת": 2, "ועדת משנה": 3}
# These "ministries" are a title of one minister, so they have no page and are never named.
NOT_A_MINISTRY = ("הקשר בין הממשלה לכנסת", "המקשרת", "המשנה לראש הממשלה")


@dataclass(frozen=True)
class Held:
    """One role, for one unbroken time."""

    kind: RoleKind
    title: str
    acting: bool
    # The latest one, for a role that ran across two.
    term: int
    # Null outside the government.
    government: int | None
    committee: Committee | None
    # Ours, across governments, and the name that the feed gives it in this one.
    ministry: Ministry | None
    ministry_name: str | None
    faction_id: int | None
    faction_name: str | None
    start: date
    end: date
    # We only know that it ended by then.
    at_the_latest: bool = False

    @property
    def runs(self) -> bool:
        return self.end == date.max

    @property
    def older(self) -> bool:
        """Whether it ended before the Knessets we cover."""
        return self.term < FIRST_COVERED_TERM

    @property
    def maybe_earlier(self) -> bool:
        """Whether it may have started before the date we have. The feed starts the rows of a
        government anew with each Knesset. So this is only for a role whose earlier row we don't have."""
        return self.government is not None and self.start == FIRST_COVERED_DAY


def _ministry(role: Role) -> Ministry | None:
    known = role.feed_ministry
    return None if known is None or any(part in known.name for part in NOT_A_MINISTRY) else known.ministry


def _joined(roles: Iterable[Held]) -> list[Held]:
    """Periods of the same role that touch become one."""
    def same(held: Held) -> tuple:
        # A government goes on when the Knesset changes. Committees and offices of the Knesset don't.
        when = (held.government,) if held.government is not None else (None, held.term)
        return (held.kind.value, held.title, held.acting, when, held.committee and held.committee.id or 0,
                held.ministry and held.ministry.id or 0, held.faction_id or 0)

    result: list[Held] = []
    for held in sorted(roles, key=lambda h: (str(same(h)), h.start, h.end)):
        last = result[-1] if result else None
        if last and same(last) == same(held) and (last.runs or held.start <= last.end + timedelta(days=1)):
            # The name of the latest row, and the end of the one that ended last.
            until = max(last, held, key=lambda h: h.end)
            result[-1] = replace(last, end=until.end, at_the_latest=until.at_the_latest, ministry_name=held.ministry_name,
                                 term=max(last.term, held.term))
        else:
            result.append(held)
    return result


def _without(member: Held, chairs: list[Held]) -> list[Held]:
    """The membership without the time in which the same person chaired that committee."""
    left = [member]
    for chair in chairs:
        left = [part for held in left for part in (
            [held] if chair.end <= held.start or chair.start >= held.end
            else [*([replace(held, end=chair.start)] if held.start < chair.start else []),
                  *([replace(held, start=chair.end)] if chair.end < held.end else [])])]
    # A membership of one day inside a longer chairmanship.
    return [held for held in left if not any(c.start <= held.start and held.end <= c.end for c in chairs)]


def order(held: Held) -> tuple:
    rank = COMMITTEE_ORDER.get(held.committee.kind, 4) if held.committee else 0
    # A minister's title without a ministry to show says less than one with it.
    bare = held.kind is RoleKind.minister and held.ministry is None
    return (ORDER[held.kind], held.acting, bare, rank, -held.start.toordinal(), held.title,
            held.committee.name if held.committee else "")


def history(roles: Iterable[Role]) -> list[Held]:
    """All roles of one person, in the order of display."""
    held = [Held(r.kind, r.title, r.acting, r.term, r.government, r.committee, ministry := None if without_ministry(r.id, r.title) else _ministry(r),
                 r.feed_ministry.name if ministry else None, r.faction_id, r.faction_name,
                 r.start_date, r.end_date, ends_at_the_latest(r.id, r.end_date)) for r in roles]
    # The feed also lists a prime minister as a minister called "prime minister".
    prime = {h.title for h in held if h.kind is RoleKind.prime_minister}
    held = _joined(h for h in held if not (h.kind is RoleKind.minister and h.title in prime))
    chairs = [h for h in held if h.kind is RoleKind.committee_chair]
    result = []
    for one in held:
        if one.kind is RoleKind.committee_member:
            result += _without(one, [c for c in chairs if c.committee.id == one.committee.id])
        else:
            result.append(one)
    return sorted(result, key=order)


def together(periods: Iterable[tuple[date, date]], apart: timedelta = timedelta(days=1)) -> list[tuple[date, date]]:
    """Periods with no more than that between them become one."""
    result: list[tuple[date, date]] = []
    for start, end in sorted(periods):
        if result and (result[-1][1] == date.max or start <= result[-1][1] + apart):
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return result


def without_a_minister(held: Iterable[Held]) -> list[tuple[date, date, bool]]:
    """The gaps of over a week between those who were ministers in one ministry, also acting ones,
    and whether it is only the latest day on which the gap can have started."""
    ministers = [h for h in held if h.kind in HEADS | {RoleKind.minister}]
    known = together([(h.start, h.end) for h in ministers], timedelta(days=7))
    unsure = {h.end for h in ministers if h.at_the_latest}
    return [(before[1], after[0], before[1] in unsure) for before, after in pairwise(known)]


def main_role(held: Iterable[Held]) -> Held | None:
    """The first role that runs now. Being on a committee without chairing it isn't one."""
    return next((h for h in held if h.runs and (h.kind not in IN_COMMITTEE or h.kind is RoleKind.committee_chair)), None)


def government_titles(held: Iterable[Held]) -> list[str]:
    """Every title that someone holds in the government now, also as a deputy minister."""
    return list(dict.fromkeys(h.title for h in held if h.runs and h.kind in HEADS | MINISTERS))


def in_government(held: Iterable[Held]) -> bool:
    """A deputy minister isn't a member of the government."""
    return any(h.runs and h.kind in HEADS | {RoleKind.minister} for h in held)
