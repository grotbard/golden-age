from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..schemas import TrendsOut
from ..trends import trends

router = APIRouter(prefix="/api", tags=["trends"])


@router.get("/trends", response_model=TrendsOut)
async def get_trends(db: AsyncSession = Depends(get_db)):
    """Every chart with the laws behind each number, all at once: which list a
    visitor opens is not something we learn."""
    return await trends(db)
