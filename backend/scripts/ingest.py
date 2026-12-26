"""Import the passed laws of every Knesset from the 25th on.

    python -m scripts.ingest
"""

import asyncio

import httpx

from app.configuration import settings
from app.db import get_db_handler
from app.knesset import import_laws


async def main() -> None:
    handler = get_db_handler()
    async with (
        handler.session() as db,
        httpx.AsyncClient(timeout=settings.knesset.timeout_seconds) as client,
    ):
        result = await import_laws(db, client)
    await handler.dispose()
    print(f"{result.new} new laws, {result.refreshed} refreshed")
    print(f"{result.to_review} laws wait for a check of whether they repeal another")


if __name__ == "__main__":
    asyncio.run(main())
