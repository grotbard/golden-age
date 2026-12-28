from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_db
from ..kept import kept
from ..models import Decision, EarlierFaction, EarlierService, FactionMembership, FinalVote, Person, Picture, Role, VoteMethod, VoteRecord, VoteResult
from ..parties import party_of
from ..people import COULD_VOTE, HAS_PAGE
from ..pictures import address, photo_out
from ..role_history import Held, government_titles, history, in_government, main_role, together
from ..schemas import (
    AnyMember, CommitteeRef, InKnesset, MainRole, MaybePage, RoleOut,
    FactionPeriod, FactionVotes, FinalVoteOut, LawVoteItem, LawVoteOut, LegislatorListItem,
    LegislatorOut, MemberVote, PathId, Period, PersonName, VoteTotals,
)
from .roles import checked_on, ministries_with_a_page
from ..votes import factions_on, israeli_day, service_on

router = APIRouter(prefix="/api", tags=["votes"])


def _end(day: date) -> date | None:
    return None if day == date.max else day


def _full_name(member: Person) -> str:
    return f"{member.first_name} {member.last_name}"


def _by_name(member: Person) -> tuple[str, str]:
    return member.last_name, member.first_name


def _totals(results: Iterable[VoteResult | None]) -> VoteTotals:
    count = Counter(result for result in results if result)
    return VoteTotals(
        in_favour=count[VoteResult.in_favour],
        against=count[VoteResult.against],
        abstained=count[VoteResult.abstained],
        present=count[VoteResult.present],
        recorded=count.total(),
    )


def _factions(member: Person) -> list[FactionPeriod]:
    return [
        FactionPeriod(
            id=m.faction_id, term=m.term, name=m.faction_name, party=party_of(m.faction_name),
            start=m.start_date, end=_end(m.end_date),
        )
        for m in member.factions
    ]


@router.get("/laws/{decision_id}/vote", response_model=LawVoteOut)
async def get_law_vote(decision_id: PathId, db: AsyncSession = Depends(get_db)):
    """The vote that passed a law, with every member who served that day."""
    law = await db.get(
        Decision, decision_id,
        options=[selectinload(Decision.final_vote).selectinload(FinalVote.records)],
    )
    if law is None:
        raise HTTPException(404, "החוק לא נמצא")
    vote = law.final_vote
    if vote is None:
        return LawVoteOut(checked_at=law.vote_checked_at, vote=None)

    day = israeli_day(vote.voted_at)
    out = FinalVoteOut(date=day, method=vote.method, totals=None, factions=[], replaced=[])
    if vote.method is not VoteMethod.show_of_hands:
        results = {record.legislator_id: record.result for record in vote.records}
        groups: dict[tuple, list[MemberVote]] = defaultdict(list)
        for member in sorted(await db.scalars(select(Person).where(COULD_VOTE)), key=_by_name):
            served, result = service_on(day, member.service), results.get(member.id)
            if served is None:
                continue
            if served == "replaced" and result is None:
                out.replaced.append(PersonName(id=member.id, name=_full_name(member)))
                continue
            faction, left = factions_on(day, member.factions)
            group = (faction.faction_id, faction.faction_name) if faction else (None, None)
            groups[group].append(MemberVote(
                id=member.id, name=_full_name(member), result=result,
                left_faction=left.faction_name if left else None,
            ))
        # The largest faction first.
        out.factions = [
            FactionVotes(id=id_, name=name, members=members)
            for (id_, name), members in sorted(
                groups.items(), key=lambda group: (-len(group[1]), group[0][1] or "")
            )
        ]
        out.totals = _totals(m.result for f in out.factions for m in f.members)
    return LawVoteOut(checked_at=law.vote_checked_at, vote=out)


def _now(held: list[Held]) -> dict:
    first = main_role(held)
    where = first and (first.committee.name if first.committee else first.ministry_name)
    return {
        "role": first and MainRole(kind=first.kind, title=first.title, at=where),
        "government_titles": government_titles(held),
        "in_government": in_government(held),
        "committees": sorted({h.committee.id for h in held if h.runs and h.committee}),
    }


def _role(held: Held, member: Person, with_page: set[int]) -> RoleOut:
    at = held.committee
    return RoleOut(
        kind=held.kind, title=held.title, acting=held.acting, term=held.term, government=held.government,
        committee=at and CommitteeRef(id=None if held.older else at.id, name=at.name, parent=at.parent and at.parent.name),
        ministry=held.ministry and MaybePage(
            id=held.ministry.id if held.ministry.id in with_page else None, name=held.ministry_name),
        faction=next((f.faction_name for f in member.factions if f.faction_id == held.faction_id), held.faction_name),
        older=held.older,
        start=held.start, end=_end(held.end), maybe_earlier=held.maybe_earlier,
        at_the_latest=held.at_the_latest,
    )


async def _small_photos(db: AsyncSession) -> dict[int, dict]:
    """By member: the address of the small photo, and its year. Whoever has none isn't in it."""
    return {id_: {"small_photo": address(tag), "photo_year": year} for id_, tag, year in await db.execute(
        select(Picture.person_id, Picture.small_tag, Picture.year).where(Picture.person_id.is_not(None)))}


@router.get("/legislators", response_model=list[LegislatorListItem])
@kept(list[LegislatorListItem])
async def list_legislators(db: AsyncSession):
    """Every member of the covered Knessets, alphabetically. Searched and filtered in the browser."""
    now: dict[int, list[Role]] = defaultdict(list)
    for role in await db.scalars(select(Role).where(Role.end_date == date.max)):
        now[role.person_id].append(role)
    photos = await _small_photos(db)
    return [
        LegislatorListItem(
            id=m.id, first_name=m.first_name, last_name=m.last_name, factions=_factions(m),
            **photos.get(m.id, {}), **_now(history(now[m.id])),
        )
        for m in sorted(await db.scalars(select(Person).where(COULD_VOTE)), key=_by_name)
    ]


@router.get("/members", response_model=list[AnyMember])
@kept(list[AnyMember])
async def list_all_members(db: AsyncSession):
    """Everyone who was ever a member, alphabetically, with their Knessets. For the menu of Knessets and the search."""
    terms: dict[int, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for id_, term in await db.execute(select(EarlierService.person_id, EarlierService.term).where(EarlierService.term.is_not(None))):
        terms[id_][term]
    for query in (
        select(EarlierFaction.person_id, EarlierFaction.term, EarlierFaction.faction_name).order_by(EarlierFaction.start_date, EarlierFaction.id),
        select(FactionMembership.legislator_id, FactionMembership.term, FactionMembership.faction_name)
            .order_by(FactionMembership.start_date, FactionMembership.id),
    ):
        for id_, term, name in await db.execute(query):
            if name not in terms[id_][term]:
                terms[id_][term].append(name)
    people = await db.execute(select(Person.id, Person.first_name, Person.last_name).where(HAS_PAGE)
                              .order_by(Person.last_name, Person.first_name, Person.id))
    photos = await _small_photos(db)
    return [AnyMember(id=p.id, first_name=p.first_name, last_name=p.last_name, **photos.get(p.id, {}), knessets=[
        InKnesset(term=term, factions=names) for term, names in sorted(terms[p.id].items(), reverse=True)]) for p in people]


@router.get("/legislators/{legislator_id}", response_model=LegislatorOut)
async def get_legislator(legislator_id: PathId, db: AsyncSession = Depends(get_db)):
    member = await db.get(Person, legislator_id)
    earlier = (await db.scalars(select(EarlierService).where(EarlierService.person_id == legislator_id))).all()
    if member is None or not (member.service or earlier):
        raise HTTPException(404, "חבר או חברת הכנסת לא נמצאו")
    rows = await db.execute(
        select(FinalVote.voted_at, Decision.id, Decision.title, VoteRecord.result)
        .join(Decision, Decision.id == FinalVote.decision_id)
        .outerjoin(
            VoteRecord,
            (VoteRecord.vote_id == FinalVote.id) & (VoteRecord.legislator_id == legislator_id),
        )
        .where(FinalVote.method != VoteMethod.show_of_hands)
        .order_by(FinalVote.voted_at.desc(), Decision.id.desc())
    )
    held = history(await db.scalars(select(Role).where(Role.person_id == legislator_id)))
    # For their page only: who could vote on a day is asked of the member's own periods.
    service = [(p.start_date, p.end_date) for p in member.service]
    service += [(p.start_date, p.end_date) for p in earlier]
    earlier_factions = [FactionPeriod(
        id=f.faction_id, term=f.term, name=f.faction_name, party=party_of(f.faction_name), start=f.start_date, end=f.end_date,
    ) for f in await db.scalars(select(EarlierFaction).where(EarlierFaction.person_id == legislator_id)
                                .order_by(EarlierFaction.start_date, EarlierFaction.id))]
    with_page = await ministries_with_a_page(db)
    photo = await db.scalar(select(Picture).where(Picture.person_id == legislator_id))
    votes, replaced = [], []
    for voted_at, law_id, title, result in rows:
        day = israeli_day(voted_at)
        served = service_on(day, member.service)
        if served is None:
            continue
        item = LawVoteItem(law_id=law_id, title=title, date=day, result=result)
        (replaced if served == "replaced" and result is None else votes).append(item)
    return LegislatorOut(
        id=member.id, first_name=member.first_name, last_name=member.last_name,
        covered=bool(member.service), factions=earlier_factions + _factions(member), photo=photo_out(photo), small_photo=photo and address(photo.small_tag), photo_year=photo and photo.year,
        service=[Period(start=start, end=_end(end)) for start, end in together(service)],
        totals=_totals(v.result for v in votes),
        votes=votes, replaced=replaced,
        **_now(held), roles=[_role(h, member, with_page) for h in held],
        checked_on=await checked_on(db), older_checked_on=await checked_on(db, older=True),
    )
