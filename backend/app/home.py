"""Whether this is the database that the accounts live in, or a backup of it that was restored.

A backup would bring back people who left. So the database remembers where it is: the address by which
the site reaches it, and the inner number of its table of citizens. A restore into a new database
changes the first, and a dump that is loaded over the old one changes the second. The accounts are then
closed, by the site itself, until scripts/after_restore.py has run.
"""

import hashlib

from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_db_handler
from .models import CitizenHome


async def _here(db: AsyncSession) -> str:
    url = make_url(get_db_handler().config.url)
    table = "" if url.get_backend_name() == "sqlite" else await db.scalar(text("SELECT 'public.citizens'::regclass::oid"))
    return hashlib.sha256(f"{url.host}:{url.port}/{url.database} {table}".encode()).hexdigest()[:32]


async def accounts_open(db: AsyncSession) -> bool:
    """Asked at every sign-in and every request of a citizen. The first site to ask after the
    migration, or after the command, is where the accounts live from then on."""
    here = await _here(db)
    known = (await db.execute(select(CitizenHome.home))).one_or_none()
    if known is None:
        return False
    if known.home is None:
        await db.execute(update(CitizenHome).where(CitizenHome.home.is_(None)).values(home=here))
        await db.commit()
        return await db.scalar(select(CitizenHome.home)) == here
    return known.home == here
