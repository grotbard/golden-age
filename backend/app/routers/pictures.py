from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..configuration import settings
from ..db import get_db
from ..models import Picture, PictureFile
from ..parties import PARTIES
from ..pictures import logo_out
from ..schemas import PartyOut
from ..site import KEEP

router = APIRouter(prefix="/api", tags=["pictures"])


@router.get("/pictures/{tag}.webp")
async def one_picture(tag: Annotated[str, Path(pattern="^[0-9a-f]{32}$")], db: AsyncSession = Depends(get_db)) -> Response:
    file = await db.get(PictureFile, tag)
    if file is None or (file.logo and not settings.party_logos):
        raise HTTPException(404, "Not found", headers={"Cache-Control": "no-store"})
    # The type is ours, never the file's word, and the import takes nothing else. NoSniff is on every answer.
    return Response(file.body, media_type="image/webp", headers={"Cache-Control": KEEP})


@router.get("/parties", response_model=list[PartyOut])
async def list_parties(db: AsyncSession = Depends(get_db)):
    """The labels of parties. Without a logo the site writes the name."""
    logos: dict[str, list] = {}
    if settings.party_logos:
        for picture in await db.scalars(select(Picture).where(Picture.party.is_not(None)).order_by(Picture.place)):
            logos.setdefault(picture.party, []).append(logo_out(picture))
    return [PartyOut(name=party.name, logos=logos.get(party.key, [])) for party in PARTIES]
