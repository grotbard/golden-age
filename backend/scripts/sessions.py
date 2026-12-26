"""Import when the plenum sat, for every Knesset that has laws in the database.

    python -m scripts.sessions --db golden_age
"""

import argparse
import asyncio

from app.db import get_db_handler
from app.sessions import import_sessions
from app.votes import feed_client
from scripts.target import add_target, confirm_target


async def main() -> None:
    handler = get_db_handler()
    async with handler.session() as db, feed_client() as client:
        count = await import_sessions(db, client)
    await handler.dispose()
    print(f"{count} sessions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_target(parser)
    confirm_target(parser.parse_args().db)
    asyncio.run(main())
