"""Import how each member voted on every law already in the database.

    python -m scripts.votes --db golden_age
"""

import argparse
import asyncio

from app.db import get_db_handler
from app.votes import feed_client, import_votes
from scripts.target import add_target, confirm_target


async def main() -> None:
    handler = get_db_handler()
    async with handler.session() as db, feed_client() as client:
        counts = await import_votes(db, client)
    await handler.dispose()
    print(", ".join(f"{n} {what}" for what, n in counts.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_target(parser)
    confirm_target(parser.parse_args().db)
    asyncio.run(main())
