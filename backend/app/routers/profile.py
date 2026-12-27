import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..consent import STATEMENT, answers_notice, consent_version, storing_allowed
from ..db import get_db
from ..forgetting import delete_answers, lock_citizen
from ..models import Citizen, CitizenAnswers, CitizenConsent, ConsentKind
from ..schemas import ConsentTextOut, ProfileIn, ProfileOut
from ..sealing import Unreadable, seal, unseal
from ..security import get_current_citizen

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/profile", tags=["profile"])


def _refused(status: int, code: str) -> HTTPException:
    return HTTPException(status, {"code": code})


async def _agreed_to(db: AsyncSession, citizen_id: int) -> CitizenConsent | None:
    """The last consent, unless it was withdrawn."""
    return await db.scalar(select(CitizenConsent).where(
        CitizenConsent.citizen_id == citizen_id, CitizenConsent.kind == ConsentKind.answers, CitizenConsent.withdrawn_at.is_(None),
    ).order_by(CitizenConsent.id.desc()).limit(1))


async def shown(db: AsyncSession, row: CitizenAnswers) -> ProfileOut:
    try:
        positions = unseal(row.citizen_id, row.sealed)
    except Unreadable:
        log.error("Saved answers could not be read: the key was changed or lost")
        positions = None
    consent = await _agreed_to(db, row.citizen_id)
    return ProfileOut(
        positions=positions, revision=row.revision, updated_at=row.updated_at,
        consent_version=consent and consent.version, ask_again=consent is None or consent.version != consent_version(),
    )


@router.get("/consent", response_model=ConsentTextOut)
async def consent_text():
    """What to show beside the choice to keep the answers."""
    if not storing_allowed():
        raise _refused(503, "storing_off")
    return ConsentTextOut(version=consent_version(), statement=STATEMENT, notice=answers_notice())


@router.get("", response_model=ProfileOut | None)
async def read_profile(citizen: Citizen = Depends(get_current_citizen), db: AsyncSession = Depends(get_db)):
    """The saved answers, or null if there are none."""
    row = await db.get(CitizenAnswers, citizen.id)
    return row and await shown(db, row)


@router.put("", response_model=ProfileOut)
async def save_profile(body: ProfileIn, citizen: Citizen = Depends(get_current_citizen), db: AsyncSession = Depends(get_db)):
    if not storing_allowed():
        raise _refused(503, "storing_off")
    if not body.consent:
        raise _refused(400, "consent_needed")
    if body.consent_version != consent_version():
        raise _refused(409, "consent_changed")
    # One save at a time for a citizen, so that two devices can't both find the same revision.
    if not await lock_citizen(db, citizen.id):
        raise HTTPException(401, "Not authenticated")
    row = await db.scalar(select(CitizenAnswers).where(CitizenAnswers.citizen_id == citizen.id).execution_options(populate_existing=True))
    if (row and row.revision) != body.revision:
        # Without the answers themselves: the page asks for them, and only whoever is signed in gets them.
        raise _refused(409, "other_answers")
    now = datetime.now(timezone.utc)
    if row is None:
        row = CitizenAnswers(citizen_id=citizen.id)
        db.add(row)
    row.sealed = seal(citizen.id, body.model_dump()["positions"])
    row.revision = uuid.uuid4()
    row.updated_at = now
    consent = await _agreed_to(db, citizen.id)
    if consent is None or consent.version != body.consent_version:
        db.add(CitizenConsent(citizen_id=citizen.id, kind=ConsentKind.answers, version=body.consent_version, given_at=now))
    await db.commit()
    return await shown(db, row)


@router.delete("", status_code=204)
async def delete_profile(citizen: Citizen = Depends(get_current_citizen), db: AsyncSession = Depends(get_db)):
    """Withdraws the consent and deletes the answers, together. Works also when storing is off."""
    await delete_answers(db, citizen.id)
    await db.commit()
    return Response(status_code=204)
