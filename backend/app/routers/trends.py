from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..schemas import TrendsOut
from ..trends import trends

router = APIRouter(prefix="/api", tags=["trends"])


@router.get("/trends", response_model=TrendsOut)
async def get_trends(db: AsyncSession = Depends(get_db)):
    """Every chart with the laws behind each number, all at once, so
    opening a list from the page doesn't tell the server which."""
    return await trends(db)
