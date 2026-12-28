"""Our own archive of the Knesset's public data, apart from the site.

    python archive.py --to postgresql://archive@localhost:PORT/NAME COMMAND

    tables            learn from the feed which tables it has: one request
    file FILE         take the tables of an earlier read from its file, without asking the feed
    first             read every table to its end, or go on from where it stopped
    new               read what was updated since the last read
    again             read whole tables again: finds what disappeared or changed without a new date
    seen --table T    say that you looked at the new fields of a table
    gone --table T --rows N   mark the N rows of a table that seemed gone at once, after you looked
    trial --pages N   about N pages: the small tables whole, the others at three places
    verify --rows N   compare N random rows with the feed
    report            what is here, and what is complete. Asks nothing
    private           count what looks like an identity number, a phone or an e-mail. Asks nothing

It needs a database of its own and refuses one that has other tables. Give a password in PGPASSWORD
or ~/.pgpass, never in the address. A read can be stopped at any moment and goes on with the same
command. A refusal by the feed stops it, and it must not be started again without finding out why.
"""

import argparse
import asyncio
import sys
from pathlib import Path

import asyncpg
import httpx

from feed import Feed, Stopped
from left_out import LEFT_OUT, MAY_READ, NEVER
from private import private
from reads import Reader, take_file
from report import report
from store import Store


def arguments(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", required=True, metavar="ADDRESS", help="the archive's database. There is no default")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("tables", "report", "private"):
        commands.add_parser(name)
    for name in ("first", "new", "again"):
        commands.add_parser(name).add_argument("--table", action="append", help="only this one. Can be given again")
    commands.add_parser("file").add_argument("file", type=Path)
    commands.add_parser("seen").add_argument("--table", required=True)
    gone = commands.add_parser("gone")
    gone.add_argument("--table", required=True)
    gone.add_argument("--rows", type=int, required=True)
    commands.add_parser("trial").add_argument("--pages", type=int, required=True)
    commands.add_parser("verify").add_argument("--rows", type=int, default=100)
    return parser.parse_args(args)


async def run(args: argparse.Namespace, client: httpx.AsyncClient | None = None, left_out=LEFT_OUT, never=NEVER, may_read=MAY_READ, **feed) -> int:
    try:
        store = await Store.open(args.to, left_out, never, may_read)
    except (Stopped, OSError, asyncpg.PostgresError) as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 1
    code = 0
    try:
        if args.command in ("file", "gone", "seen", "report", "private") and await store.tables(all_of_them=True):
            await store.check_what_is_left_out()
        if args.command == "file":
            await take_file(store, args.file)
        elif args.command == "seen":
            await store.seen(args.table)
        elif args.command == "gone":
            await store.really_gone(args.table, args.rows)
        elif args.command not in ("report", "private"):
            async with client or httpx.AsyncClient(timeout=60) as asked:
                reader = Reader(store, Feed(asked, failed=store.problem, **feed))
                await reader.describe()
                if args.command in ("first", "new", "again"):
                    await getattr(reader, args.command)(args.table)
                elif args.command == "trial":
                    await reader.trial(args.pages)
                elif args.command == "verify":
                    code = 0 if await reader.verify(args.rows) else 1
    except (Stopped, asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as exc:
        if not store.db.is_closed():
            await store.problem(f"STOPPED: {exc}")
        print(f"STOPPED: {exc}", file=sys.stderr)
        code = 1
    finally:
        if args.command != "verify" and not store.db.is_closed():
            lines = await report(store)
            if args.command in ("trial", "private") and not code:
                lines += await private(store)
            print("\n".join(lines))
        await store.close()
    return code


def main() -> int:
    try:
        return asyncio.run(run(arguments()))
    except KeyboardInterrupt:
        print("Stopped. The same command goes on from here.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
