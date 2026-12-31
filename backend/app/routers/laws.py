from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..axes import axes_payload
from ..domains import domains_payload
from ..configuration import settings
from ..covered import COVERED
from ..db import get_db
from ..excerpt import official_excerpt
from ..explanations import explained, explanation_of
from ..kept import kept
from ..models import Decision, DecisionAnalysis, DecisionDomain, DecisionSource, DecisionSubject, Effect, Ruling, Scope, Validity, domains_of
from ..knesset import as_utc
from ..our_topics import our_topics, reason_of
from ..official_status import Status, official_status, statuses_read_at
from ..schemas import CoverageOut, DecisionDetail, DecisionListItem, ExplanationOut, OfficialStatusOut, PathId
from ..score import Lean, lean_of
from ..text_corrections import CORRECTIONS, corrections_of
from ..votes import israeli_day

router = APIRouter(prefix="/api", tags=["laws"])

# What str.strip takes off, for the database.
BLANK = " \t\n\r\v\f\u00a0"
# What a law is about.
ABOUT = selectinload(Decision.domain_rows), selectinload(Decision.subject_rows)

@router.get("/axes")
async def list_axes() -> list[dict]:
    return axes_payload()


@router.get("/domains")
async def list_domains() -> list[dict]:
    """The fixed tags that say what a law is about."""
    return domains_payload()


def _filled(fields: dict) -> dict:
    """Without what is null, false or an empty list. The browser puts those back."""
    # A score of 0 stays: it equals False, but it says something.
    return {name: value for name, value in fields.items() if value is not None and value is not False and value != []}


@router.get("/laws", responses={200: {"model": list[DecisionListItem]}})
@kept()
async def list_laws(db: AsyncSession):
    """Every decision with its tags, without its texts. Empty fields are left out.

    Unpaged on purpose: the browser computes the personal verdict and filters
    by it, so a visitor's political views never have to be sent here.
    """
    order = Decision.published_at.desc().nulls_last(), Decision.id.desc()
    full = or_(COVERED, Decision.maybe_repealed_by_id.is_not(None), Decision.rulings.any())
    covered = await db.scalars(select(Decision).where(full).options(selectinload(Decision.repeals), *ABOUT).order_by(*order))
    # Nothing else is known of the others, and there are thousands of them.
    older = await db.execute(
        select(
            Decision.id, Decision.title, Decision.term, Decision.committee, Decision.published_at, Decision.missing_since,
            (func.trim(func.coalesce(Decision.official_summary, ""), BLANK) != "").label("has_summary"))
        .where(not_(full)).order_by(*order))
    given, subjects = defaultdict(list), defaultdict(list)
    for law, domain, basis in await db.execute(select(DecisionDomain.decision_id, DecisionDomain.domain, DecisionDomain.basis)):
        given[law].append((domain, basis))
    for law, subject in await db.execute(select(DecisionSubject.decision_id, DecisionSubject.subject)):
        subjects[law].append(subject)

    ours, with_ours = await our_topics(db), await explained(db)

    def about(id_: int) -> dict:
        domains, by = domains_of(given[id_], subjects[id_])
        return {"domains": domains, "domains_by": by}

    laws = [(law.published_at, law.id, DecisionListItem.model_validate(law).model_dump(mode="json") | {"our_topics": ours.get(law.id), "explained": law.id in with_ours}) for law in covered]
    laws += [
        (law.published_at, law.id, {
            "id": law.id, "title": law.title, "term": law.term, "committee": law.committee,
            "published_at": law.published_at and f"{as_utc(law.published_at).astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
            "lean": lean_of(False, (), law.has_summary).lean, "missing": law.missing_since is not None, "our_topics": ours.get(law.id), "explained": law.id in with_ours, **about(law.id),
        })
        for law in older
    ]
    # Together again, the newest first. A law of the latest Knesset without a date has passed and waits
    # for its publication, so it is newer than any with one. An older one without a date comes last.
    latest = max((fields["term"] or 0 for *_, fields in laws), default=0)

    def newest(law) -> tuple:
        published, id_, fields = law
        return (1, as_utc(published), id_) if published else (2 if latest and fields["term"] == latest else 0, id_)

    laws.sort(key=newest, reverse=True)
    # Most laws have no summary, so that is what a missing `lean` means.
    return [_filled(fields | {"lean": None if fields["lean"] == Lean.no_summary else fields["lean"]}) for *_, fields in laws]


@router.get("/coverage", response_model=CoverageOut)
async def coverage(db: AsyncSession = Depends(get_db)):
    """How many laws have no summary, and since which Knesset most of them do."""
    rows = (await db.execute(
        select(Decision.term, func.count(), func.count(func.nullif(Decision.official_summary, "")))
        .where(Decision.source == DecisionSource.knesset_law, Decision.term.is_not(None))
        .group_by(Decision.term).order_by(Decision.term)
    )).tuples().all()
    return CoverageOut(
        laws=sum(laws for _, laws, _ in rows),
        without_summary=sum(laws - summarised for _, laws, summarised in rows),
        summaries_since_term=next((term for term, laws, summarised in rows if summarised * 2 > laws), None),
    )


@router.get("/laws/summaries", responses={200: {"model": dict[int, dict[str, str]]}})
@kept()
async def list_summaries(db: AsyncSession):
    """The short text of every law that has one, by law id: ours as "plain",
    or the start of the Knesset's as "official".

    Apart from the list, to keep that small. Always all of them: asking only
    for the laws on screen would tell us what the visitor filtered by.

    A repealed law has both: its repealing law's row quotes the official one.
    """
    rows = await db.execute(
        select(
            Decision.id, Decision.title, Decision.plain_summary, Decision.official_summary,
            Decision.repeal.has(),
        )
        # The order is part of what an ETag compares.
        .where(or_(Decision.plain_summary.is_not(None), Decision.official_summary.is_not(None)))
        .order_by(Decision.id)
    )
    texts: dict[int, dict[str, str]] = {}
    for id_, title, plain, official, repealed in rows:
        text = {"plain": plain} if plain else {}
        if (not plain or repealed) and (excerpt := official_excerpt(title, official)):
            text["official"] = excerpt
        if text:
            texts[id_] = text
    return texts


@router.get("/laws/example", response_model=DecisionDetail | None)
async def get_example(db: AsyncSession = Depends(get_db)):
    """The law the home page explains the site with, once chosen and analysed.
    Never a repealed, void or temporary one."""
    if not settings.example_bill:
        return None
    return await db.scalar(
        select(Decision).where(
            COVERED,
            Decision.external_id == settings.example_bill,
            Decision.analyzed_at.is_not(None),
            ~Decision.repeal.has(),
            ~Decision.rulings.any(Ruling.effect == Effect.void),
            Decision.maybe_repealed_by_id.is_(None),
            ~Decision.validity.has(Validity.scope != Scope.none),
        )
        .options(selectinload(Decision.repeals), *ABOUT)
    )


@router.get("/laws/{decision_id}", response_model=DecisionDetail)
async def get_law(decision_id: PathId, db: AsyncSession = Depends(get_db)):
    decision = await db.get(Decision, decision_id, options=[selectinload(Decision.repeals), *ABOUT])
    if decision is None:
        raise HTTPException(404, "החוק לא נמצא")
    detail = DecisionDetail.model_validate(decision)
    detail.our_topics = (await our_topics(db)).get(decision.id, [])
    detail.our_topic_reason = reason_of(decision)
    if decision.analyzed_at and decision.external_id in {c.bill for c in CORRECTIONS}:
        latest = await db.scalar(
            select(DecisionAnalysis).where(DecisionAnalysis.decision_id == decision.id).order_by(DecisionAnalysis.id.desc()).limit(1))
        found = corrections_of(decision.external_id, latest.plain_summary, latest.tags) if latest else []
        detail.text_corrected = any(c.ours is not None for c in found)
        detail.left_out_axes = [c.axis for c in found if c.ours is None]
    if explanation := explanation_of(decision):
        detail.explained, detail.our_explanation = True, ExplanationOut.model_validate(explanation)
    if (found := await official_status(db, decision, israeli_day(datetime.now(timezone.utc)))) and (read_at := await statuses_read_at(db)):
        detail.official_status = OfficialStatusOut(
            status=found.status, ended_on=found.finish_date if found.status is Status.expired else None, read_on=israeli_day(read_at))
    return detail
