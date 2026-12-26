"""Import passed laws.  Usage: python -m scripts.ingest [--term 25]"""

import argparse
import asyncio

from app.db import get_db_handler
from app.knesset import import_term


async def main(term: int) -> None:
    handler = get_db_handler()
    async with handler.session() as db:
        new, refreshed = await import_term(db, term)
    await handler.dispose()
    print(f"Knesset {term}: {new} new laws, {refreshed} refreshed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--term", type=int, default=25)
    asyncio.run(main(parser.parse_args().term))
