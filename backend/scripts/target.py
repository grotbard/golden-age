"""Makes every script that writes name its database.

The address in .env may be a real database, and a variable set in one terminal
is missing in the next. So the name is asked for, and must match the settings.
"""

import argparse

from sqlalchemy.engine import make_url

from app.configuration import settings


def add_target(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", metavar="NAME", help="name of the database to write to (required)")


def confirm_target(name: str | None, how: str = "--db ") -> None:
    """Print the target, and stop unless `name` is its name."""
    database = make_url(settings.database.url).database
    print(f"Database: {settings.database.safe_url}", flush=True)
    if not name:
        raise SystemExit(f"Nothing was written. To write to this database, add: {how}{database}")
    if name != database:
        raise SystemExit(
            f"Nothing was written. You named {name}, but the settings point to {database}. "
            "Set GOLDEN_DB__URL to the database you want."
        )
