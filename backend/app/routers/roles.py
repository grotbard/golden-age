from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..covered import FIRST_COVERED_TERM, is_covered
from ..db import get_db
from ..kept import kept
from ..models import Committee, Ministry, MinistryId, Person, Role
from ..people import COULD_VOTE, HAS_PAGE
from ..role_corrections import CORRECTIONS, MINISTRY_NAMES, SPELLING, correct, ends_at_the_latest, public_link, spelled
from ..role_history import NOT_A_MINISTRY, Held, government_titles, history, in_government, order, without_a_minister
from ..roles import FIELD_MOVED_TO
from ..schemas import CommitteeOut, CorrectedName, CorrectedRole, CorrectionsOut, Gap, Holder, MinisterOutside, MinistryOut, Named, PathId, ShownRole
from ..sync import roles_checked_at
from ..votes import israeli_day

router = APIRouter(prefix="/api", tags=["roles"])


async def checked_on(db: AsyncSession, older: bool = False) -> date | None:
    at = await roles_checked_at(db, older)
    return at and israeli_day(at)


async def ministries_with_a_page(db: AsyncSession) -> set[int]:
    """Those that someone held in the covered Knessets. Those that ended before have none."""
    return set(await db.scalars(select(MinistryId.ministry_id).join(
        Role, Role.ministry_id == MinistryId.id).where(Role.term >= FIRST_COVERED_TERM)))


def _by_person(roles: list[Role]) -> list[tuple[Held, Person]]:
    """Every role since the covered Knessets. Older rows only tell when such a role really began."""
    by_person: dict[int, list[Role]] = defaultdict(list)
    for role in roles:
        by_person[role.person_id].append(role)
    return [(held, own[0].person) for own in by_person.values() for held in history(own) if not held.older]


async def _holders(db: AsyncSession, found: list[tuple[Held, Person]]) -> list[Holder]:
    """Who holds a role now first, then the latest."""
    members = set(await db.scalars(select(Person.id).where(HAS_PAGE)))
    found = sorted(found, key=lambda f: (
        not f[0].runs, *(order(f[0])[:2] if f[0].runs else (-f[0].end.toordinal(), *order(f[0])[:2])),
        f[1].last_name, f[1].first_name))
    return [Holder(
        person_id=person.id, name=f"{person.first_name} {person.last_name}", is_member=person.id in members,
        kind=held.kind, title=held.title, acting=held.acting, government=held.government,
        start=held.start, end=None if held.runs else held.end, maybe_earlier=held.maybe_earlier,
        at_the_latest=held.at_the_latest,
    ) for held, person in found]


@router.get("/committees", response_model=list[Named])
@kept(list[Named])
async def list_committees(db: AsyncSession):
    """The committees that someone is on now, for the filter of the members' list."""
    now = select(Role.committee_id).where(Role.end_date == date.max, Role.committee_id.is_not(None))
    return [Named(id=c.id, name=c.name)
            for c in await db.scalars(select(Committee).where(Committee.id.in_(now)).order_by(Committee.name, Committee.id))]


@router.get("/committees/{committee_id}", response_model=CommitteeOut)
async def get_committee(committee_id: PathId, db: AsyncSession = Depends(get_db)):
    committee = await db.get(Committee, committee_id)
    if committee is None or not is_covered(committee.term):
        raise HTTPException(404, "הוועדה לא נמצאה")
    parts = await db.scalars(select(Committee).where(Committee.parent_id == committee_id).order_by(Committee.name))
    roles = (await db.scalars(select(Role).where(Role.committee_id == committee_id))).all()
    return CommitteeOut(
        id=committee.id, name=committee.name, term=committee.term,
        parent=committee.parent and Named(id=committee.parent.id, name=committee.parent.name),
        subcommittees=[Named(id=c.id, name=c.name) for c in parts],
        holders=await _holders(db, _by_person(roles)), checked_on=await checked_on(db),
    )


@router.get("/ministries/{ministry_id}", response_model=MinistryOut)
async def get_ministry(ministry_id: PathId, db: AsyncSession = Depends(get_db)):
    ministry = await db.get(Ministry, ministry_id)
    if (ministry is None or any(part in ministry.name for part in NOT_A_MINISTRY)
            or ministry_id not in await ministries_with_a_page(db)):
        raise HTTPException(404, "המשרד לא נמצא")
    roles = (await db.scalars(select(Role).join(MinistryId).where(MinistryId.ministry_id == ministry_id))).all()
    found = _by_person(roles)
    other = FIELD_MOVED_TO.get(ministry.name)
    moved_to = other and await db.scalar(select(Ministry).where(Ministry.name == other).limit(1))
    return MinistryOut(
        id=ministry.id, name=ministry.name, field_moved_to=moved_to and Named(id=moved_to.id, name=moved_to.name),
        holders=await _holders(db, found), checked_on=await checked_on(db),
        gaps=[Gap(start=start, end=end, at_the_latest=unsure) for start, end, unsure in without_a_minister(held for held, _ in found)],
    )


@router.get("/government/without-a-page", response_model=list[MinisterOutside])
@kept(list[MinisterOutside])
async def ministers_without_a_page(db: AsyncSession):
    """Who is in the government now and isn't in the list of the covered Knessets' members."""
    by_person: dict[int, list[Role]] = defaultdict(list)
    for role in await db.scalars(select(Role).join(Person).where(Role.end_date == date.max, ~COULD_VOTE)):
        by_person[role.person_id].append(role)
    found = [(own[0].person, held) for own in by_person.values() if in_government(held := history(own))]
    with_page = set(await db.scalars(select(Person.id).where(HAS_PAGE)))
    return [MinisterOutside(id=p.id if p.id in with_page else None, name=f"{p.first_name} {p.last_name}", titles=government_titles(held))
            for p, held in sorted(found, key=lambda f: (f[0].last_name, f[0].first_name))]


@router.get("/roles/corrected", response_model=CorrectionsOut)
@kept(CorrectionsOut)
async def corrected_roles(db: AsyncSession):
    """The rows of the Knesset's data that we show otherwise, from the lists that the import applies."""
    names = {p.id: f"{p.first_name} {p.last_name}" for p in await db.scalars(
        select(Person).where(Person.id.in_({known.person_id for known in CORRECTIONS.values()})))}
    out = []
    for id_, known in sorted(CORRECTIONS.items(), key=lambda item: item[1].start, reverse=True):
        if known.person_id not in names:
            continue
        right = correct(id_, known.person_id, known.title, known.start, known.end, known.ministry_id)
        shown = right.end and ShownRole(
            title=spelled(known.shown or known.title), start=right.start, end=right.end, at_the_latest=ends_at_the_latest(id_, right.end),
            ministry="" if known.without_ministry else known.ministry and known.ministry[1], government=known.government)
        # A limit that the row doesn't reach changes nothing.
        if shown and (shown.title, shown.start, shown.end, shown.ministry) == (known.title, known.start, known.end, None):
            continue
        out.append(CorrectedRole(name=names[known.person_id], title=known.title, start=known.start,
                                 end=None if known.end == date.max else known.end, shown=shown, source=known.source,
                                 source_url=public_link(known.source_url),
                                 ministry=known.feed_ministry if shown else None, government=known.feed_government if shown else None))
    return CorrectionsOut(
        roles=out, titles=[CorrectedName(wrong=wrong, right=right, source="הכתיב הנכון ברור מהתואר עצמו.") for wrong, right in SPELLING],
        ministries=[CorrectedName(**name._asdict()) for name in MINISTRY_NAMES.values()])
