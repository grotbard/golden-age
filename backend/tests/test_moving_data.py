"""Loads and restores with real dumps: no load may touch an account, and no backup may bring one back.
Postgres, as in test_postgres.py."""
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.account_tables import KNOWN
from app.configuration import DatabaseSettings
from app.db import DatabaseHandler, set_db_handler
from app.models import Citizen
from app.security import create_session_token

from .test_accounts import OTHER_VIEWS, said
from .test_postgres import SERVER, alembic

pytestmark = [
    pytest.mark.skipif(not SERVER, reason="GOLDEN_TEST_POSTGRES is not set"),
    pytest.mark.skipif(not shutil.which("pg_restore"), reason="pg_dump and pg_restore are not on the PATH"),
]
BACKEND = Path(__file__).parents[1]
PLAIN = SERVER.replace("+asyncpg", "")


@pytest.fixture
async def names():
    """Two databases: where data comes from, and where it goes."""
    names = [f"golden_age_test_{secrets.token_hex(4)}" for _ in range(2)]
    server = create_async_engine(f"{SERVER}/postgres", isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        for name in names:
            await connection.execute(text(f"CREATE DATABASE {name}"))
    assert alembic(names[0], "upgrade", "head").returncode == 0
    yield names
    async with server.connect() as connection:
        for name in names:
            await connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
    await server.dispose()


async def ask(name: str, *queries: str) -> list[tuple]:
    """The rows of the last one. Leaves no connection open."""
    engine = create_async_engine(f"{SERVER}/{name}")
    try:
        async with engine.begin() as connection:
            for query in queries:
                result = await connection.execute(text(query))
            return [tuple(row) for row in result] if result.returns_rows else []
    finally:
        await engine.dispose()


def script(module: str, name: str, *options: str, typed: str = "", **addresses: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", f"scripts.{module}", "--db", name, *options], input=typed, capture_output=True, text=True, cwd=BACKEND,
                          env=os.environ | {"GOLDEN_DB__URL": f"{PLAIN}/{name}"} | {k: f"{PLAIN}/{v}" for k, v in addresses.items()})


def law(n: int) -> str:
    return ("INSERT INTO decisions (source, external_id, title, term, source_url, documents, awaiting_check, confirmed)"
            f" VALUES ('knesset_law', '{n}', 'law {n}', 25, 'https://x', '[]', false, true)")


JOIN = ("INSERT INTO citizens (google_sub, full_name, session_version) VALUES ('made up', '', 0)",
        "INSERT INTO citizen_answers VALUES (1, 'sealed', gen_random_uuid(), now())",
        "INSERT INTO citizen_consents (citizen_id, kind, version, given_at) VALUES (1, 'answers', '1', now())",
        "INSERT INTO citizen_deletions (citizen_id, what, deleted_at) VALUES (7, 'account', now())")
ACCOUNTS = " UNION ALL ".join(f"SELECT '{name}', to_jsonb(t)::text FROM {name} t" for name in KNOWN)


async def test_a_load_brings_the_laws_and_leaves_the_accounts(names):
    source, target = names
    assert alembic(target, "upgrade", "head").returncode == 0
    await ask(source, law(1), "INSERT INTO citizens (google_sub, full_name, session_version) VALUES ('of the source', '', 0)")
    await ask(target, law(2), *JOIN)
    before = await ask(target, ACCOUNTS)
    assert len(before) == 5
    done = script("load", target, GOLDEN_LOAD_FROM=source)
    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    assert "golden:golden" not in done.stdout
    assert await ask(target, ACCOUNTS) == before
    assert await ask(target, "SELECT title FROM decisions") == [("law 1",)]
    # The next one to join gets a number of their own.
    assert await ask(target, "INSERT INTO citizens (google_sub, full_name, session_version) VALUES ('next', '', 0) RETURNING id") == [(2,)]
    # And the triggers came along.
    [(old,)] = await ask(target, "SELECT string_agg(value::text, '' ORDER BY writer) FROM data_version")
    await ask(target, law(3))
    assert await ask(target, "SELECT string_agg(value::text, '' ORDER BY writer) FROM data_version") != [(old,)]


async def test_a_load_refuses_what_it_does_not_know(names):
    source, target = names
    assert alembic(target, "upgrade", "0020").returncode == 0
    refused = script("load", target, GOLDEN_LOAD_FROM=source)
    assert refused.returncode == 1 and "Upgrade first" in refused.stderr
    assert alembic(target, "upgrade", "head").returncode == 0
    same = script("load", target, GOLDEN_LOAD_FROM=target)
    assert same.returncode == 1 and "the same database" in same.stderr
    # A table with another name, which is an account table only through its links.
    await ask(target, "CREATE TABLE letters (id bigint REFERENCES citizen_consents(id))", law(2))
    refused = script("load", target, GOLDEN_LOAD_FROM=source)
    assert refused.returncode == 1 and "letters" in refused.stderr
    assert await ask(target, "SELECT title FROM decisions") == [("law 2",)]


async def test_a_load_that_would_change_the_accounts_is_undone(names):
    source, target = names
    assert alembic(target, "upgrade", "head").returncode == 0
    await ask(target, law(2), *JOIN)
    # Something in the source that reaches the accounts while it is loaded.
    await ask(source, law(1), "CREATE FUNCTION reach() RETURNS int LANGUAGE plpgsql AS"
              " $$ BEGIN DELETE FROM public.citizen_answers; RETURN 1; END $$",
              "CREATE TABLE trap (n int)", "INSERT INTO trap VALUES (1)", "CREATE INDEX trap_index ON trap (n)",
              "CREATE MATERIALIZED VIEW reached AS SELECT public.reach() AS n")
    before = await ask(target, ACCOUNTS)
    refused = script("load", target, GOLDEN_LOAD_FROM=source)
    assert refused.returncode == 1 and "The number of accounts" in refused.stderr
    assert await ask(target, ACCOUNTS) == before and await ask(target, "SELECT title FROM decisions") == [("law 2",)]


def copy(source: str, target: str, dump: Path, restore: bool) -> None:
    if restore:
        subprocess.run(["pg_restore", "-d", f"{PLAIN}/{target}", dump], check=True, capture_output=True)
    else:
        subprocess.run(["pg_dump", "-Fc", "-f", dump, f"{PLAIN}/{source}"], check=True, capture_output=True)


@pytest.fixture
async def restored(names, client, storing, tmp_path):
    """1 stays, 2 deletes the account, 3 the answers, 4 deletes them and saves new ones before the backup.
    After the backup 5 joins. Returns the sessions, and the two databases without an open connection."""
    original, backup = names
    handler = DatabaseHandler(DatabaseSettings(url=f"{SERVER}/{original}"))
    set_db_handler(handler)
    sessions = {}

    async def join(n):
        async with handler.session() as db:
            citizen = Citizen(google_sub=f"g{n}")
            db.add(citizen)
            await db.commit()
            assert citizen.id == n
            sessions[n] = {"Authorization": f"Bearer {create_session_token(citizen)}"}

    async def call(method, path, n, code=204, **more):
        answer = await client.request(method, path, headers=sessions[n], **more)
        assert answer.status_code == code, answer.text
    for n in (1, 2, 3, 4):
        await join(n)
        await call("PUT", "/api/profile", n, 200, json=said())
    await call("DELETE", "/api/profile", 4)
    await call("PUT", "/api/profile", 4, 200, json=said(OTHER_VIEWS))
    copy(original, backup, tmp_path / "dump", restore=False)
    moment = datetime.now(timezone.utc)
    await call("DELETE", "/api/auth/me", 2)
    await call("DELETE", "/api/profile", 3)
    await call("POST", "/api/auth/logout-everywhere", 1)
    await join(5)
    await handler.dispose()
    copy(original, backup, tmp_path / "dump", restore=True)
    yield original, backup, sessions, moment
    set_db_handler(None)


async def open_site(client, name, sessions) -> dict:
    """Who is still signed in there."""
    handler = DatabaseHandler(DatabaseSettings(url=f"{SERVER}/{name}"))
    set_db_handler(handler)
    seen = {n: (await client.get("/api/auth/me", headers=headers)).status_code for n, headers in sessions.items()}
    await handler.dispose()
    return seen


STATE = ("SELECT c.id, a.citizen_id IS NOT NULL, (SELECT count(*) FROM citizen_consents o WHERE o.citizen_id = c.id AND withdrawn_at IS NULL)"
         " FROM citizens c LEFT JOIN citizen_answers a ON a.citizen_id = c.id ORDER BY c.id")
NEXT = "INSERT INTO citizens (google_sub, full_name, session_version) VALUES ('new', '', 0) RETURNING id"


async def test_a_restored_backup_brings_nobody_back(restored, client):
    original, backup, sessions, _ = restored
    # What the backup alone would do.
    assert [row[:2] for row in await ask(backup, STATE)] == [(1, True), (2, True), (3, True), (4, True)]
    # So the site refuses by itself, whoever asks.
    assert set((await open_site(client, backup, sessions)).values()) == {503}
    assert (await open_site(client, original, sessions))[3] == 200
    for _ in range(2):
        done = script("after_restore", backup, GOLDEN_RESTORED_FROM=original)
        assert done.returncode == 0, done.stderr
        # The new answers of 4 are newer than what 4 deleted.
        assert await ask(backup, STATE) == [(1, True, 1), (3, False, 0), (4, True, 1)]
        assert await ask(backup, "SELECT citizen_id, what FROM citizen_deletions ORDER BY deleted_at") == [(4, "answers"), (2, "account"), (3, "answers")]
    assert set((await open_site(client, backup, sessions)).values()) == {401}
    # Not 5, whose old session would open this account.
    assert await ask(backup, NEXT) == [(6,)]
    assert set((await open_site(client, backup, sessions)).values()) == {401}


async def test_without_the_original_every_restored_account_goes(restored, client):
    _, backup, _, moment = restored
    when = (moment + timedelta(seconds=1)).isoformat()
    lost = ("after_restore", backup, "--original-lost", "--backup-of", when)
    before = await ask(backup, STATE)
    for typed in ("", "yes\n", "remove 3 accounts from " + backup):
        assert "Nothing was changed" in script(*lost, typed=typed).stderr and await ask(backup, STATE) == before
    done = script(*lost, typed=f"remove 4 accounts from {backup}\n")
    assert done.returncode == 0 and "Removed 4 accounts" in done.stdout and "GOLDEN_SECURITY__SECRET_KEY" in done.stdout, done.stderr
    assert await ask(backup, "SELECT count(*) FROM citizen_answers") == [(0,)]
    # A second run leaves those who joined since.
    await ask(backup, "INSERT INTO citizens (google_sub, full_name, session_version, created_at) VALUES ('new', '', 0, now() + interval '1 hour')")
    [emptied] = await ask(backup, "SELECT emptied_at FROM citizen_home")
    assert emptied[0] is not None
    assert "Removed 0 accounts" in script(*lost, typed=f"remove 0 accounts from {backup}\n").stdout
    assert await ask(backup, "SELECT emptied_at FROM citizen_home") == [emptied]
    handler = DatabaseHandler(DatabaseSettings(url=f"{SERVER}/{backup}"))
    set_db_handler(handler)
    config = (await client.get("/api/auth/config")).json()
    await handler.dispose()
    assert config["storing"] is True and config["emptied_at"] is not None


async def test_refuses_a_database_that_is_in_use(restored):
    original, backup, _, _ = restored
    before = await ask(backup, STATE)
    engine = create_async_engine(f"{SERVER}/{backup}")
    async with engine.connect():
        refused = script("after_restore", backup, GOLDEN_RESTORED_FROM=original)
    await engine.dispose()
    assert refused.returncode == 1 and "may be using it" in refused.stderr
    assert "the same database" in script("after_restore", backup, GOLDEN_RESTORED_FROM=backup).stderr
    assert "Set GOLDEN_RESTORED_FROM" in script("after_restore", backup).stderr
    assert script("after_restore", backup, "--original-lost").returncode == 2
    assert await ask(backup, STATE) == before


async def test_a_dump_loaded_over_the_same_database_closes_the_accounts(restored, client, tmp_path):
    """The address is the same, so the table's own number tells."""
    original, _, sessions, _ = restored
    subprocess.run(["pg_restore", "--clean", "--if-exists", "-d", f"{PLAIN}/{original}", tmp_path / "dump"], check=True, capture_output=True)
    assert set((await open_site(client, original, sessions)).values()) == {503}


async def test_a_database_that_only_moved(restored, client):
    _, backup, sessions, _ = restored
    assert "Nothing was changed" in script("after_restore", backup, "--only-moved", typed="yes\n").stderr
    assert (await open_site(client, backup, sessions))[3] == 503
    assert script("after_restore", backup, "--only-moved", typed=f"{backup} was not restored\n").returncode == 0
    assert (await open_site(client, backup, sessions))[3] == 200
