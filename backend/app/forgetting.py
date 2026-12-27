"""Deleting what is kept about a citizen, so that a restored backup can't bring it back."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Citizen, CitizenAnswers, CitizenConsent, CitizenDeletion, ConsentKind, Deleted

# A day longer than any backup is kept.
REMEMBERED = timedelta(days=8)


async def forget_old_deletions(db: AsyncSession) -> None:
    await db.execute(delete(CitizenDeletion).where(CitizenDeletion.deleted_at < datetime.now(timezone.utc) - REMEMBERED))


async def _remember(db: AsyncSession, citizen_id: int, what: Deleted) -> None:
    await forget_old_deletions(db)
    db.add(CitizenDeletion(citizen_id=citizen_id, what=what, deleted_at=datetime.now(timezone.utc)))


async def lock_citizen(db: AsyncSession, citizen_id: int) -> bool:
    """Every change to what is kept about a citizen waits here for the one before it. False: they are gone."""
    return await db.scalar(select(Citizen.id).where(Citizen.id == citizen_id).with_for_update()) is not None


async def delete_answers(db: AsyncSession, citizen_id: int) -> None:
    """The answers and the consent to keep them, together. The caller commits."""
    await lock_citizen(db, citizen_id)
    gone = await db.execute(delete(CitizenAnswers).where(CitizenAnswers.citizen_id == citizen_id))
    ended = await db.execute(update(CitizenConsent).where(
        CitizenConsent.citizen_id == citizen_id, CitizenConsent.kind == ConsentKind.answers, CitizenConsent.withdrawn_at.is_(None),
    ).values(withdrawn_at=datetime.now(timezone.utc)))
    if gone.rowcount or ended.rowcount:
        await _remember(db, citizen_id, Deleted.answers)


async def delete_citizen(db: AsyncSession, citizen: Citizen) -> None:
    """With everything that links to them. The caller commits."""
    if not await lock_citizen(db, citizen.id):
        return
    await _remember(db, citizen.id, Deleted.account)
    await db.delete(citizen)
