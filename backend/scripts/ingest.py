"""Import the passed laws of every Knesset from the 25th on.

    python -m scripts.ingest --db golden_age
"""

import argparse
import asyncio

import httpx

from app.configuration import settings
from app.db import get_db_handler
from app.knesset import import_laws
from scripts.target import add_target, confirm_target


async def main() -> None:
    handler = get_db_handler()
    async with (
        handler.session() as db,
        httpx.AsyncClient(timeout=settings.knesset.timeout_seconds) as client,
    ):
        result = await import_laws(db, client)
    await handler.dispose()
    print(f"{len(result.laws.new)} new laws, {len(result.laws.changed)} changed, "
          f"{len(result.laws.missing)} gone from the feed")
    print(f"{result.to_review} laws wait for a check of whether they repeal another")
    if result.unknown_rulings:
        print(f"Bills in app/rulings.py that are not stored: {result.unknown_rulings}")
    print(f"{result.validity.undated} laws are temporary with no date in their summary")
    print(
        f"{len(result.validity.to_read)} laws wait to be read for an end date"
        " (listed by scripts.end_dates)"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_target(parser)
    confirm_target(parser.parse_args().db)
    asyncio.run(main())
