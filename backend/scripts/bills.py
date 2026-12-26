"""Count the private bills of every Knesset that has laws in the database.

    python -m scripts.bills --db golden_age
"""

import argparse
import asyncio

from app.bills import import_bill_counts
from app.db import get_db_handler
from app.votes import feed_client
from scripts.target import add_target, confirm_target


async def main() -> None:
    handler = get_db_handler()
    async with handler.session() as db, feed_client() as client:
        counts = await import_bill_counts(db, client)
    await handler.dispose()
    for c in counts:
        print(f"Knesset {c.term}: {c.submitted} private bills, {c.passed} passed, {c.merged} merged, "
              f"{c.merged_into_passed} of them into a bill that passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_target(parser)
    confirm_target(parser.parse_args().db)
    asyncio.run(main())
