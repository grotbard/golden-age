from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import PoliticalProfile, User
from ..schemas import ProfileIn, ProfileOut
from ..security import get_current_user

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileOut | None)
async def read_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """The saved profile, or null — in which case the UI offers the questionnaire."""
    return await db.get(PoliticalProfile, user.id)


@router.put("", response_model=ProfileOut)
async def save_profile(
    body: ProfileIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not body.consent:
        raise HTTPException(400, "נדרשת הסכמה מפורשת לשמירת עמדות פוליטיות")
    now = datetime.now(timezone.utc)
    profile = await db.get(PoliticalProfile, user.id)
    if profile is None:
        profile = PoliticalProfile(user_id=user.id)
        db.add(profile)
    profile.positions = body.model_dump()["positions"]
    profile.origin = "questionnaire"
    profile.consented_at = now
    profile.updated_at = now
    await db.commit()
    return profile


@router.delete("", status_code=204)
async def delete_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    profile = await db.get(PoliticalProfile, user.id)
    if profile is not None:
        await db.delete(profile)
        await db.commit()
    return Response(status_code=204)
