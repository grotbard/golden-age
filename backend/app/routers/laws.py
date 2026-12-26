from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..axes import axes_payload
from ..configuration import settings
from ..db import get_db
from ..excerpt import official_excerpt
from ..models import Decision, DecisionSource
from ..schemas import DecisionDetail, DecisionListItem

router = APIRouter(prefix="/api", tags=["laws"])

@router.get("/axes")
async def list_axes() -> list[dict]:
    return axes_payload()


@router.get("/laws", response_model=list[DecisionListItem])
async def list_laws(db: AsyncSession = Depends(get_db)):
    """Every decision with its tags, without its texts.

    Unpaged on purpose: the browser computes the personal verdict and filters
    by it, so a visitor's political views never have to be sent here.
    """
    query = (
        select(Decision)
        .options(selectinload(Decision.repeals))
        .order_by(Decision.published_at.desc().nulls_last(), Decision.id.desc())
    )
    return (await db.scalars(query)).all()


@router.get("/laws/summaries")
async def list_summaries(db: AsyncSession = Depends(get_db)) -> dict[int, dict[str, str]]:
    """The short text of every law that has one, by law id: ours as "plain",
    or the start of the Knesset's as "official".

    Apart from the list, to keep that small. Always all of them: asking only
    for the laws on screen would tell us what the visitor filtered by.
    """
    rows = await db.execute(
        select(
            Decision.id, Decision.title, Decision.plain_summary, Decision.official_summary
        )
    )
    texts: dict[int, dict[str, str]] = {}
    for id_, title, plain, official in rows:
        if plain:
            texts[id_] = {"plain": plain}
        elif excerpt := official_excerpt(title, official):
            texts[id_] = {"official": excerpt}
    return texts


@router.get("/laws/example", response_model=DecisionDetail | None)
async def get_example(db: AsyncSession = Depends(get_db)):
    """The law the home page explains the site with, once chosen and analysed.
    Never a repealed one."""
    if not settings.example_bill:
        return None
    return await db.scalar(
        select(Decision).where(
            Decision.source == DecisionSource.knesset_law,
            Decision.external_id == settings.example_bill,
            Decision.analyzed_at.is_not(None),
            ~Decision.repeal.has(),
        )
        .options(selectinload(Decision.repeals))
    )


@router.get("/laws/{decision_id}", response_model=DecisionDetail)
async def get_law(decision_id: int, db: AsyncSession = Depends(get_db)):
    decision = await db.get(Decision, decision_id, options=[selectinload(Decision.repeals)])
    if decision is None:
        raise HTTPException(404, "החוק לא נמצא")
    return decision
