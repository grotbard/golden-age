import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..axes import axes_payload
from ..domains import domains_payload
from ..configuration import settings
from ..covered import COVERED
from ..db import get_db
from ..excerpt import official_excerpt
from ..models import Decision, DecisionDomain, DecisionSource, DecisionSubject, Effect, Ruling, Scope, Validity, domains_of
from ..knesset import as_utc
from ..official_status import Status, official_status, statuses_read_at
from ..schemas import CoverageOut, DecisionDetail, DecisionListItem, OfficialStatusOut, PathId
from ..votes import israeli_day

router = APIRouter(prefix="/api", tags=["laws"])

# What a law is about.
ABOUT = selectinload(Decision.domain_rows), selectinload(Decision.subject_rows)

@router.get("/axes")
async def list_axes() -> list[dict]:
    return axes_payload()


@router.get("/domains")
async def list_domains() -> list[dict]:
    """The fixed tags that say what a law is about."""
    return domains_payload()


def _json(request: Request, value: object) -> Response:
    """The value, or a 304 if the browser already has it. These lists are large and rarely change."""
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    # Weak, since the body can also be sent compressed.
    tag = f'W/"{hashlib.sha256(body).hexdigest()[:24]}"'
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    if tag in [known.strip() for known in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _filled(fields: dict) -> dict:
    """Without what is null, false or an empty list. The browser puts those back."""
    return {name: value for name, value in fields.items() if value not in (None, False, [])}


@router.get("/laws", responses={200: {"model": list[DecisionListItem]}})
async def list_laws(request: Request, db: AsyncSession = Depends(get_db)):
    """Every decision with its tags, without its texts. Empty fields are left out.

    Unpaged on purpose: the browser computes the personal verdict and filters
    by it, so a visitor's political views never have to be sent here.
    """
    order = Decision.published_at.desc().nulls_last(), Decision.id.desc()
    full = or_(COVERED, Decision.maybe_repealed_by_id.is_not(None), Decision.rulings.any())
    covered = await db.scalars(select(Decision).where(full).options(selectinload(Decision.repeals), *ABOUT).order_by(*order))
    # Nothing else is known of the others, and there are thousands of them.
    older = await db.execute(
        select(Decision.id, Decision.title, Decision.term, Decision.committee, Decision.published_at, Decision.missing_since)
        .where(not_(full)).order_by(*order))
    given, subjects = defaultdict(list), defaultdict(list)
    for law, domain, basis in await db.execute(select(DecisionDomain.decision_id, DecisionDomain.domain, DecisionDomain.basis)):
        given[law].append((domain, basis))
    for law, subject in await db.execute(select(DecisionSubject.decision_id, DecisionSubject.subject)):
        subjects[law].append(subject)

    def about(id_: int) -> dict:
        domains, by = domains_of(given[id_], subjects[id_])
        return {"domains": domains, "domains_by": by}

    laws = [(law.published_at, law.id, DecisionListItem.model_validate(law).model_dump(mode="json")) for law in covered]
    laws += [
        (law.published_at, law.id, {
            "id": law.id, "title": law.title, "term": law.term, "committee": law.committee,
            "published_at": law.published_at and f"{as_utc(law.published_at).astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
            "missing": law.missing_since is not None, **about(law.id),
        })
        for law in older
    ]
    # Together again, the newest first and those without a date last.
    laws.sort(key=lambda law: (law[0] is not None, as_utc(law[0]) or law[1], law[1]), reverse=True)
    return _json(request, [_filled(fields) for *_, fields in laws])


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
async def list_summaries(request: Request, db: AsyncSession = Depends(get_db)):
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
    return _json(request, texts)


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
    if (found := await official_status(db, decision, israeli_day(datetime.now(timezone.utc)))) and (read_at := await statuses_read_at(db)):
        detail.official_status = OfficialStatusOut(
            status=found.status, ended_on=found.finish_date if found.status is Status.expired else None, read_on=israeli_day(read_at))
    return detail
