"""Loads the laws' data of one database into another, and never touches the accounts there.

    GOLDEN_LOAD_FROM=postgresql://… GOLDEN_DB__URL=postgresql://… python -m scripts.load --db golden_age

GOLDEN_DB__URL is the one that is written to, and --db its name. Everything happens in one
transaction. It is undone if the number of accounts, answers, consents or deletions differs at the end.
"""

import argparse
import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.account_tables import FIND, KNOWN, PREFIX
from app.configuration import DatabaseSettings, settings
from scripts.target import add_target, confirm_target


def _tool(name: str, url: URL, *options: str) -> subprocess.CompletedProcess:
    # The password goes by the environment: other users of the computer can read a command line.
    about = {"PGHOST": url.host, "PGPORT": url.port, "PGUSER": url.username, "PGPASSWORD": url.password, "PGDATABASE": url.database}
    done = subprocess.run([name, *options], capture_output=True, text=True,
                          env=os.environ | {key: str(value) for key, value in about.items() if value})
    if done.returncode:
        raise SystemExit(f"Nothing was changed. {name} failed: {done.stderr.strip()[-2000:]}")
    return done


async def _look(url: URL) -> tuple[list[str], str]:
    """Its account tables, and its version."""
    engine = create_async_engine(url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            tables = list(await connection.scalars(text(FIND)))
            return tables, await connection.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        await engine.dispose()


def _checked(sql: Path, dump: Path) -> None:
    """The dump, between a count of the accounts and a comparison with it."""
    names = ", ".join(f"public.{name}" for name in KNOWN)
    count = " UNION ALL ".join(f"SELECT '{name}' AS name, count(*) AS n FROM public.{name}" for name in KNOWN)
    with sql.open("w") as out:
        # Nobody joins or saves while it runs, so any difference is the load's.
        out.write(f"LOCK TABLE {names} IN SHARE MODE;\nCREATE TEMP TABLE before_load ON COMMIT DROP AS {count};\n")
        out.write(dump.read_text())
        out.write(f"""
DO $$ BEGIN
    IF EXISTS (SELECT * FROM pg_temp.before_load FULL JOIN ({count}) AS after_load USING (name)
               WHERE before_load.n IS DISTINCT FROM after_load.n) THEN
        RAISE EXCEPTION 'The number of accounts, answers, consents or deletions changed';
    END IF;
END $$;
""")


async def main() -> int:
    source = make_url(DatabaseSettings(url=os.environ.get("GOLDEN_LOAD_FROM", "")).url) if os.environ.get("GOLDEN_LOAD_FROM") else None
    if source is None:
        raise SystemExit("Nothing was changed. Set GOLDEN_LOAD_FROM to the address of the database to read.")
    target = make_url(settings.database.url)
    if (source.host, source.port, source.database) == (target.host, target.port, target.database):
        raise SystemExit("Nothing was changed. Both addresses are of the same database.")
    (source_tables, source_version), (target_tables, target_version) = await _look(source), await _look(target)
    if source_version != target_version:
        raise SystemExit(f"Nothing was changed. The source is at {source_version} and the target at {target_version}. Upgrade first.")
    for where, tables in (("source", source_tables), ("target", target_tables)):
        if tables != KNOWN:
            raise SystemExit(f"Nothing was changed. The account tables of the {where} are {tables}, and this code knows {KNOWN}.")
    with tempfile.TemporaryDirectory() as folder:
        packed, dump, sql = (Path(folder) / name for name in ("dump", "dump.sql", "load.sql"))
        # The pattern also leaves out their counters.
        _tool("pg_dump", source, "-Fc", f"--exclude-table=public.{PREFIX}*", "-f", str(packed))
        _tool("pg_restore", target, "--clean", "--if-exists", "--no-owner", "--no-privileges", "-f", str(dump), str(packed))
        _checked(sql, dump)
        _tool("psql", target, "-X", "-q", "-v", "ON_ERROR_STOP=1", "--single-transaction", "-f", str(sql))
    print("Loaded. The accounts are as they were.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_target(parser)
    confirm_target(parser.parse_args().db)
    sys.exit(asyncio.run(main()))
