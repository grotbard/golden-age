from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..schemas import CheckedOut
from ..sync import STALE_AFTER, laws_checked_at

router = APIRouter(prefix="/api", tags=["sync"])


@router.get("/checked", response_model=CheckedOut)
async def checked(db: AsyncSession = Depends(get_db)):
    """When our laws were last compared with the Knesset's."""
    at = await laws_checked_at(db)
    return CheckedOut(at=at, stale=at is not None and datetime.now(timezone.utc) - at > STALE_AFTER)
