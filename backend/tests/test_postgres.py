"""What SQLite can't show: requests at the same moment, and the migrations.

Needs a server, and makes and removes a database of its own on it. Better not the one on port
5434, which holds the real data:

    GOLDEN_TEST_POSTGRES=postgresql+asyncpg://golden:golden@localhost:5440 .venv/bin/python -m pytest -q tests/test_postgres.py
"""
import asyncio
import os
import secrets
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.configuration import DatabaseSettings, settings
from app.db import DatabaseHandler, set_db_handler
from app.knesset import write_laws
from app.main import app
from app.models import Citizen, CitizenDeletion, Deleted
from app.security import create_session_token
from app.sync import only_one, run_roles

from .test_accounts import said
from .test_admin import KEY, LAW
from .test_sync import Feed

SERVER = os.environ.get("GOLDEN_TEST_POSTGRES", "")
pytestmark = pytest.mark.skipif(not SERVER, reason="GOLDEN_TEST_POSTGRES is not set")
DOMAINS = {"domains": ["social"]}


@pytest.fixture
async def name():
    name = f"golden_age_test_{secrets.token_hex(4)}"
    server = create_async_engine(f"{SERVER}/postgres", isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))
    yield name
    async with server.connect() as connection:
        await connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    await server.dispose()


def alembic(name: str, *command: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"db={name}", *command], capture_output=True, text=True,
        cwd=Path(__file__).parents[1], env=os.environ | {"GOLDEN_DB__URL": f"{SERVER}/{name}"})


@pytest.fixture
async def handler(name):
    assert alembic(name, "upgrade", "head").returncode == 0
    handler = DatabaseHandler(DatabaseSettings(url=f"{SERVER}/{name}"))
    set_db_handler(handler)
    yield handler
    set_db_handler(None)
    await handler.dispose()


@pytest.fixture
async def owner(handler, monkeypatch):
    monkeypatch.setattr(settings.security, "admin_key", SecretStr(KEY))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", headers={"X-Admin-Key": KEY}) as client:
        yield client


async def test_the_owners_way_to_delete_an_account_works_as_the_readme_says(handler):
    readme = (Path(__file__).parents[2] / "README.md").read_text()
    command = readme.split("```sql\nBEGIN;\n", 1)[1].split("COMMIT;", 1)[0]
    async with handler.session() as db:
        db.add_all([Citizen(google_sub="a", email="address@example.com"), Citizen(google_sub="b", email="other@example.com")])
        await db.flush()
        await db.execute(text("INSERT INTO citizen_consents (citizen_id, kind, version, given_at) SELECT id, 'joining', 'v', now() FROM citizens"))
        await db.commit()
    async with handler.engine.begin() as connection:
        assert (await connection.execute(text(command))).rowcount == 1
    assert await rows(handler, "SELECT email FROM citizens") == [("other@example.com",)]
    assert await rows(handler, "SELECT count(*) FROM citizen_consents") == [(1,)]
    async with handler.session() as db:
        assert [d.what for d in await db.scalars(select(CitizenDeletion))] == [Deleted.account]


async def rows(handler, query: str) -> list[tuple]:
    async with handler.engine.connect() as connection:
        return [tuple(row) for row in await connection.execute(text(query))]


async def test_the_same_law_at_the_same_moment(owner, handler):
    for n in range(20):
        answers = await asyncio.gather(*(owner.post("/api/laws", json=LAW | {"external_id": str(100 + n)}) for _ in range(4)))
        assert sorted(a.status_code for a in answers) == [201, 409, 409, 409]
    assert await rows(handler, "SELECT count(*) FROM decisions") == [(20,)]


async def test_a_law_saved_between_our_look_and_our_save(owner, handler, monkeypatch):
    """Without the lock the database's own rule still refuses the second one."""
    async def no_lock(_):
        await asyncio.sleep(0)
    monkeypatch.setattr("app.routers.admin.one_at_a_time", no_lock)
    for n in range(20):
        answers = await asyncio.gather(*(owner.post("/api/laws", json=LAW | {"external_id": str(100 + n)}) for _ in range(4)))
        assert sorted(a.status_code for a in answers) == [201, 409, 409, 409]


async def test_tags_at_the_same_moment(owner):
    await owner.post("/api/laws", json=LAW)
    answers = await asyncio.gather(*(owner.put("/api/laws/by-bill/5001/domains", json=DOMAINS) for _ in range(8)))
    assert {a.status_code for a in answers} == {200}


@pytest.mark.parametrize("call, there, then", [("POST", False, 409), ("DELETE", True, 409), ("PUT", True, 200)])
async def test_while_the_sync_saves_the_same_law(owner, handler, call, there, then):
    if there:
        await owner.post("/api/laws", json=LAW)
    async with handler.session() as db:
        await write_laws(db, [Feed.bill(5001, "שם הכנסת")])
        path = {"POST": "/api/laws", "DELETE": "/api/laws/by-bill/5001", "PUT": "/api/laws/by-bill/5001/domains"}[call]
        waiting = asyncio.create_task(owner.request(call, path, json={"POST": LAW, "PUT": DOMAINS}.get(call)))
        await asyncio.sleep(0.5)
        assert not waiting.done()
        await db.commit()
    assert (await waiting).status_code == then
    assert await rows(handler, "SELECT title, confirmed FROM decisions") == [("שם הכנסת", True)]


async def test_the_sync_waits_for_a_law_that_is_being_removed(owner, handler):
    await owner.post("/api/laws", json=LAW)
    async with handler.engine.connect() as remover:
        await remover.execute(text("DELETE FROM decisions"))

        async def save():
            async with handler.session() as db:
                await write_laws(db, [Feed.bill(5001, "שם הכנסת")])
                await db.commit()
        saving = asyncio.create_task(save())
        await asyncio.sleep(0.5)
        assert not saving.done()
        await remover.commit()
    await saving
    assert await rows(handler, "SELECT title, confirmed FROM decisions") == [("שם הכנסת", True)]


async def test_the_migration(owner, handler, name):
    assert alembic(name, "downgrade", "0013").returncode == 0
    async with handler.engine.begin() as connection:
        await connection.execute(text(
            "INSERT INTO decisions (source, external_id, title, source_url, documents, awaiting_check)"
            " VALUES ('knesset_law', '1', 'חוק', 'https://knesset.gov.il', '[]', false)"))
    before = await rows(handler, "SELECT * FROM decisions")
    assert alembic(name, "upgrade", "head").returncode == 0
    assert await rows(handler, "SELECT confirmed FROM decisions") == [(True,)]
    assert await rows(handler, "SELECT * FROM decision_domains") == []
    async with handler.engine.connect() as connection:
        with pytest.raises(Exception, match="known_domain"):
            await connection.execute(text("INSERT INTO decision_domains SELECT id, 'sport', 'person' FROM decisions"))

    # Not while a law would become visible.
    await owner.post("/api/laws", json=LAW)
    version = await rows(handler, "SELECT version_num FROM alembic_version")
    refused = alembic(name, "downgrade", "0013")
    assert refused.returncode != 0 and "Nothing was changed: 1 laws were added by hand" in refused.stderr
    assert await rows(handler, "SELECT version_num FROM alembic_version") == version
    assert (await owner.delete("/api/laws/by-bill/5001")).status_code == 204
    assert alembic(name, "downgrade", "0013").returncode == 0
    await handler.engine.dispose()
    assert await rows(handler, "SELECT * FROM decisions") == before
    assert alembic(name, "upgrade", "head").returncode == 0
    check = alembic(name, "check")
    assert "decision_domains" not in check.stdout + check.stderr and "confirmed" not in check.stdout + check.stderr


async def test_the_roles_alone_wait_for_no_one(handler):
    """They take the same lock as the sync, so nothing is read or saved while it is held."""
    feed = Feed()

    def only_roles():
        return run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    async with only_one(handler) as alone:
        assert alone and await only_roles() is None
    assert feed.asked == [] and await rows(handler, "SELECT count(*) FROM role_reads") == [(0,)]
    done = await only_roles()
    assert done["covered"][1]["new"] == 1 and done["older"][1]["roles"] == 0
    assert await rows(handler, "SELECT older, count(*) FROM role_reads GROUP BY older ORDER BY older") == [(False, 1), (True, 1)]


async def test_two_devices_that_save_at_the_same_moment(handler, storing):
    async with handler.session() as db:
        citizen = Citizen(google_sub="g")
        db.add(citizen)
        await db.commit()
        headers = {"Authorization": f"Bearer {create_session_token(citizen)}", "Origin": settings.frontend_url}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=headers) as client:
        revision = None
        for _ in range(10):
            answers = await asyncio.gather(*(client.put("/api/profile", json=said(revision=revision)) for _ in range(4)))
            assert sorted(a.status_code for a in answers) == [200, 409, 409, 409]
            revision = next(a.json()["revision"] for a in answers if a.status_code == 200)
        # A save while the account is deleted brings nothing back.
        saved, deleted = await asyncio.gather(client.put("/api/profile", json=said(revision=revision)), client.delete("/api/auth/me"))
        assert deleted.status_code == 204 and saved.status_code in (200, 401)
    assert await rows(handler, "SELECT (SELECT count(*) FROM citizens), (SELECT count(*) FROM citizen_answers), (SELECT count(*) FROM citizen_consents)") == [(0, 0, 0)]


async def test_no_saved_view_is_lost_or_left_in_the_clear_by_the_migration(handler, name):
    assert alembic(name, "downgrade", "0020").returncode == 0
    async with handler.engine.begin() as connection:
        await connection.execute(text("INSERT INTO users (email, google_sub, full_name, session_version) VALUES ('a@example.com', 'g', '', 3)"))
        await connection.execute(text("INSERT INTO political_profiles (user_id, positions, origin, consented_at) VALUES (1, '{}', 'questionnaire', now())"))
    refused = alembic(name, "upgrade", "head")
    assert refused.returncode != 0 and "Nothing was changed: 1 saved views" in refused.stderr
    async with handler.engine.begin() as connection:
        await connection.execute(text("DELETE FROM political_profiles"))
    assert alembic(name, "upgrade", "head").returncode == 0
    # The account itself goes along, and a way in is needed.
    assert await rows(handler, "SELECT id, email, google_sub, session_version FROM citizens") == [(1, "a@example.com", "g", 3)]
    async with handler.engine.connect() as connection:
        with pytest.raises(Exception, match="a_way_in"):
            await connection.execute(text("INSERT INTO citizens (full_name, session_version) VALUES ('', 0)"))


async def test_saving_on_one_device_while_withdrawing_on_another(handler, storing):
    async with handler.session() as db:
        citizen = Citizen(google_sub="g")
        db.add(citizen)
        await db.commit()
        headers = {"Authorization": f"Bearer {create_session_token(citizen)}", "Origin": settings.frontend_url}
    kept = "SELECT (SELECT count(*) FROM citizen_answers), (SELECT count(*) FROM citizen_consents WHERE withdrawn_at IS NULL)"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=headers) as client:
        for _ in range(25):
            now = (await client.get("/api/profile")).json()
            if now is None:
                now = (await client.put("/api/profile", json=said(revision=None))).json()
            save = said(revision=now["revision"])
            *saved, withdrawn = await asyncio.gather(
                client.put("/api/profile", json=save), client.put("/api/profile", json=save), client.delete("/api/profile"))
            assert withdrawn.status_code == 204 and {a.status_code for a in saved} <= {200, 409}
            # The withdrawal is the last word: whoever waited for it holds a revision that is gone.
            assert await rows(handler, kept) == [(0, 0)]
        # Two devices delete the account together: it is remembered once.
        both = await asyncio.gather(*(client.delete("/api/auth/me") for _ in range(2)))
        assert 204 in {a.status_code for a in both} and {a.status_code for a in both} <= {204, 401}
    assert await rows(handler, "SELECT count(*) FROM citizen_deletions WHERE what = 'account'") == [(1,)]
