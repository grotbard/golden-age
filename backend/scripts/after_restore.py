"""Run once a backup was restored, before the site uses the restored database.

Without it a backup would bring back people who deleted their account or their answers since. And the
counter of accounts goes back too, so a new person could get the number of someone who joined after
the backup, whose old session would then open the new person's account.

    GOLDEN_RESTORED_FROM=postgresql://… GOLDEN_DB__URL=postgresql://… python -m scripts.after_restore --db golden_age

GOLDEN_DB__URL is the restored database, and --db its name. GOLDEN_RESTORED_FROM is the original,
which is only read. If the original can't be read, nobody knows what was deleted. Then this removes
every account that the backup holds, and those people join again:

    … python -m scripts.after_restore --db golden_age --original-lost --backup-of 2026-12-28T10:00+02:00

It can run twice: only what is older than its deletion, or than the backup, is removed.

Until it has run, the site itself keeps the accounts closed on a restored database (app/home.py). It
also does when only the address of the database has changed. Then nothing was restored:

    … python -m scripts.after_restore --db golden_age --only-moved
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.account_tables import FIND, KNOWN
from app.configuration import DatabaseSettings, settings
from scripts.target import add_target, confirm_target


async def _ready(restored: AsyncConnection) -> None:
    others = await restored.scalar(text(
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() AND backend_type = 'client backend'"))
    if others:
        raise SystemExit(f"Nothing was changed. {others} others are connected to this database, so the site may be using it. "
                         "Run this before the site is pointed at it.")
    if (tables := list(await restored.scalars(text(FIND)))) != KNOWN:
        raise SystemExit(f"Nothing was changed. The account tables are {tables}, and this code knows {KNOWN}.")


async def _number(connection: AsyncConnection) -> int:
    """The last one given, also if that account is gone."""
    return await connection.scalar(text("SELECT CASE WHEN is_called THEN last_value ELSE 0 END FROM citizens_id_seq"))


async def follow(restored: AsyncConnection, original: AsyncConnection) -> str:
    deletions = (await original.execute(text("SELECT citizen_id, what, deleted_at FROM citizen_deletions ORDER BY id"))).all()
    accounts = answers = 0
    for id_, what, at in deletions:
        about = {"id": id_, "at": at}
        if what == "account":
            accounts += (await restored.execute(text("DELETE FROM citizens WHERE id = :id AND created_at < :at"), about)).rowcount
        else:
            answers += (await restored.execute(text("DELETE FROM citizen_answers WHERE citizen_id = :id AND updated_at < :at"), about)).rowcount
            await restored.execute(text(
                "UPDATE citizen_consents SET withdrawn_at = :at"
                " WHERE citizen_id = :id AND kind = 'answers' AND given_at < :at AND withdrawn_at IS NULL"), about)
        # For the next restore, of a backup that is taken from here.
        await restored.execute(text(
            "INSERT INTO citizen_deletions (citizen_id, what, deleted_at) SELECT CAST(:id AS bigint), CAST(:what AS varchar), CAST(:at AS timestamptz)"
            " WHERE NOT EXISTS (SELECT 1 FROM citizen_deletions WHERE citizen_id = :id AND what = :what AND deleted_at = :at)"),
            about | {"what": what})
    last = max(await _number(restored), await _number(original))
    if last:
        await restored.execute(text("SELECT setval('citizens_id_seq', :last)"), {"last": last})
    newest = text("SELECT coalesce(max(session_version), 0) FROM citizens")
    await restored.execute(text("UPDATE citizens SET session_version = :next"),
                           {"next": max(await restored.scalar(newest), await original.scalar(newest)) + 1})
    return f"Deleted again: {accounts} accounts, and the answers of {answers} others. Everyone has to sign in again."


async def without_original(restored: AsyncConnection, backup_of: datetime) -> str:
    gone = (await restored.execute(text("DELETE FROM citizens WHERE created_at <= :at"), {"at": backup_of})).rowcount
    if gone:
        await restored.execute(text("UPDATE citizen_home SET emptied_at = now()"))
    return (f"Removed {gone} accounts, since nobody knows which of them were deleted after the backup.\n"
            "NOW REPLACE GOLDEN_SECURITY__SECRET_KEY before the site starts: old sessions could open the accounts of others.")


def _typed(sentence: str, why: str) -> None:
    print(f"{why}\nTo go on, type: {sentence}", flush=True)
    if sys.stdin.readline().strip() != sentence:
        raise SystemExit("Nothing was changed.")


async def main(backup_of: datetime | None, only_moved: bool) -> int:
    engine = create_async_engine(settings.database.url, hide_parameters=True)
    other = None
    try:
        async with engine.begin() as restored:
            await _ready(restored)
            name = make_url(settings.database.url).database
            if only_moved:
                _typed(f"{name} was not restored", "If this is a restored backup, people who left will come back.")
                said = "The accounts open at the next visit."
            elif backup_of:
                count = await restored.scalar(text("SELECT count(*) FROM citizens WHERE created_at <= :at"), {"at": backup_of})
                _typed(f"remove {count} accounts from {name}", "This removes every restored account, with its answers. It can't be undone.")
                said = await without_original(restored, backup_of)
            else:
                address = os.environ.get("GOLDEN_RESTORED_FROM", "")
                if not address:
                    raise SystemExit("Nothing was changed. Set GOLDEN_RESTORED_FROM to the address of the original database.")
                url = make_url(DatabaseSettings(url=address).url)
                here = make_url(settings.database.url)
                if (url.host, url.port, url.database) == (here.host, here.port, here.database):
                    raise SystemExit("Nothing was changed. Both addresses are of the same database.")
                other = create_async_engine(url, hide_parameters=True)
                async with other.connect() as original:
                    said = await follow(restored, original)
            # The next site that asks makes it the home of the accounts.
            await restored.execute(text("UPDATE citizen_home SET home = NULL"))
    finally:
        await engine.dispose()
        if other:
            await other.dispose()
    print(said)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_target(parser)
    parser.add_argument("--original-lost", action="store_true", help="the original database can't be read any more")
    parser.add_argument("--backup-of", type=datetime.fromisoformat, metavar="TIME", help="the moment that was restored, with its time zone")
    parser.add_argument("--only-moved", action="store_true", help="nothing was restored: only the address of the database changed")
    args = parser.parse_args()
    if args.only_moved and args.original_lost:
        parser.error("choose --only-moved or --original-lost")
    if args.original_lost != bool(args.backup_of):
        parser.error("--original-lost and --backup-of go together")
    if args.backup_of and args.backup_of.tzinfo is None:
        parser.error("--backup-of needs a time zone, such as +02:00")
    confirm_target(args.db)
    sys.exit(asyncio.run(main(args.backup_of, args.only_moved)))
