from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..axes import axes_payload
from ..db import get_db
from ..models import Decision
from ..schemas import DecisionDetail, DecisionListItem

router = APIRouter(prefix="/api", tags=["laws"])


@router.get("/axes")
async def list_axes() -> list[dict]:
    return axes_payload()


@router.get("/laws", response_model=list[DecisionListItem])
async def list_laws(
    term: int = Query(25, description="Knesset number"),
    db: AsyncSession = Depends(get_db),
):
    """Every decision of a term with its tags.

    Unpaged on purpose: the browser computes the personal verdict and filters
    by it, so a visitor's political views never have to be sent here.
    """
    query = (
        select(Decision)
        .where(Decision.term == term)
        .order_by(Decision.published_at.desc().nulls_last(), Decision.id.desc())
    )
    return (await db.scalars(query)).all()


@router.get("/laws/{decision_id}", response_model=DecisionDetail)
async def get_law(decision_id: int, db: AsyncSession = Depends(get_db)):
    decision = await db.get(Decision, decision_id)
    if decision is None:
        raise HTTPException(404, "החוק לא נמצא")
    return decision
