"""A copy of the archive in one file, and the proof that it can be brought back.

    python dump.py --to postgresql://archive@localhost:PORT/NAME --folder FOLDER [--prove]

The folder is outside the repository. A file's name has the database, the time, and whether the copy is
proven. Only a run with `--prove` that went well removes old copies, and only of the same database: the last
four that are proven stay, and the last four that aren't. `--prove` restores the new copy
into a database made for it on the same server, compares every row of every table, and removes that
database again. It needs the right to create one, and room for a second archive.
"""

import argparse
import asyncio
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg

from store import LOCK

KEPT = 4


class Failed(Exception):
    pass


def run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        # Its words may quote a row, so they aren't repeated.
        raise Failed(f"{command[0]} failed with {done.returncode}")


async def contents(address: str) -> dict[str, tuple]:
    """Of every table, how many rows it has, and a sum over all that they say."""
    db = await asyncpg.connect(address, server_settings={"timezone": "UTC"})
    try:
        tables = await db.fetch("SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('archive', 'feed') ORDER BY 1, 2")
        return {f"{schema}.{table}": tuple(await db.fetchrow(
            f'SELECT count(*), coalesce(sum(hashtextextended(t::text, 0)::numeric), 0) FROM "{schema}"."{table}" t')) for schema, table in tables}
    finally:
        await db.close()


async def prove(address: str, file: Path) -> int:
    before = await contents(address)
    name = f"archive_restore_{secrets.token_hex(4)}"
    other = urlunsplit(urlsplit(address)._replace(path=f"/{name}"))
    db = await asyncpg.connect(address)
    try:
        await db.execute(f"CREATE DATABASE {name}")
        try:
            run("pg_restore", "--exit-on-error", "--no-owner", "--dbname", other, str(file))
            after = await contents(other)
        finally:
            await db.execute(f"DROP DATABASE {name} WITH (FORCE)")
    finally:
        await db.close()
    if wrong := sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name)):
        raise Failed(f"the restored copy differs in {', '.join(wrong)}")
    print(f"Restored: {len(after)} tables with {sum(rows for rows, _ in after.values()):,} rows, all equal")
    return len(after)


async def dump(address: str, folder: Path, proven: bool) -> Path:
    folder = folder.expanduser().resolve()
    if any((one / ".git").exists() for one in (folder, *folder.parents)):
        raise Failed("the folder is inside a repository")
    if not folder.is_dir():
        raise Failed("there is no such folder")
    db = await asyncpg.connect(address)
    try:
        # Held to the end, so no command changes the archive between the copy and the proof.
        if not await db.fetchval("SELECT pg_try_advisory_lock($1)", LOCK):
            raise Failed("another command is working on this archive")
        if not await db.fetchval("SELECT to_regclass('archive.passes') IS NOT NULL"):
            raise Failed("there is no archive in this database")
        name = await db.fetchval("SELECT current_database()")
        if not re.fullmatch(r"[\w-]+", name):
            raise Failed("the database's name can't be part of a file's name")
        file = folder / f"{name}-{datetime.now():%Y%m%d-%H%M%S}{'.proven' if proven else ''}.dump"
        part = file.with_suffix(".part")
        os.close(os.open(part, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        try:
            run("pg_dump", "--format=custom", "--no-owner", "--file", str(part), address)
            if proven:
                await prove(address, part)
            part.rename(file)
        finally:
            part.unlink(missing_ok=True)
    finally:
        await db.close()
    if proven:
        for kind in (r"\.proven", ""):
            ours = re.compile(rf"{re.escape(name)}-\d{{8}}-\d{{6}}{kind}\.dump")
            for old in sorted(one for one in folder.iterdir() if ours.fullmatch(one.name))[:-KEPT]:
                old.unlink()
    print(f"{file}: {file.stat().st_size / 1e6:.1f} MB{'' if proven else ', NOT PROVEN'}")
    return file


def main(args: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", required=True, metavar="ADDRESS", help="the archive's database")
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--prove", action="store_true")
    asked = parser.parse_args(args)
    try:
        asyncio.run(dump(asked.to, asked.folder, asked.prove))
    except (Failed, OSError, asyncpg.PostgresError) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
