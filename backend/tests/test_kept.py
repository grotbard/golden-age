"""The answers that are kept ready show every change at once. Postgres, as in test_postgres.py."""
import asyncio
import gzip
import shutil
import subprocess

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from app import kept, knesset
from app.account_tables import KNOWN
from app.db import DatabaseHandler
from app.models import Base, Decision
from app.sync import run_roles, run_subjects
from app.tagging import Accepted, LawAnalysis, TagDraft, apply_analysis

from .test_admin import LAW
from .test_postgres import SERVER, handler, name, owner, rows  # noqa: F401
from .test_sync import Feed, lists  # noqa: F401

pytestmark = pytest.mark.skipif(not SERVER, reason="GOLDEN_TEST_POSTGRES is not set")
# Nothing that is kept shows them. The last two aren't data.
NOT_WATCHED = {*KNOWN, "alembic_version", "data_version"}
TABLES = sorted(set(Base.metadata.tables) - NOT_WATCHED)
LISTS = ["/api/laws", "/api/laws/summaries", "/api/trends", "/api/legislators", "/api/committees", "/api/government/without-a-page", "/api/members", "/api/roles/corrected"]


@pytest.fixture(autouse=True)
def nothing_kept():
    for one in kept.ALL:
        one.answer, one.building = None, asyncio.Lock()


@pytest.fixture
def built(monkeypatch):
    """The names of what is built, in order."""
    built, real = [], kept.Kept._build

    async def build(self, db):
        built.append(self.name)
        return await real(self, db)
    monkeypatch.setattr(kept.Kept, "_build", build)
    return built


async def version(handler):  # noqa: F811
    async with handler.session() as db:
        return await kept.data_version(db)


async def add(owner, handler, bill, title):  # noqa: F811
    """A law added by hand shows only after the Knesset's list has it, so it's marked as found there."""
    assert (await owner.post("/api/laws", json=LAW | {"external_id": bill, "title": title})).status_code == 201
    async with handler.engine.begin() as connection:
        await connection.execute(text("UPDATE decisions SET confirmed = true"))


async def all_of(client):
    return {path: (await client.get(path)).json() for path in LISTS}


async def shows(client, changed: str):
    """What the site answers is what it would answer with nothing kept, and `changed` is in it."""
    now = await all_of(client)
    nothing = [(one, one.answer) for one in kept.ALL]
    for one in kept.ALL:
        one.answer = None
    assert await all_of(client) == now and changed in str(now)
    for one, answer in nothing:
        one.answer = answer


async def test_every_table_is_watched(handler):  # noqa: F811
    there = {t for t, in await rows(handler, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    watched = {t for t, in await rows(handler, "SELECT tgrelid::regclass::text FROM pg_trigger WHERE tgname = 'data_changed' AND tgenabled = 'O'")}
    assert watched == there - NOT_WATCHED == set(TABLES)


async def test_any_write_changes_the_version_and_nothing_else_does(handler):  # noqa: F811
    seen = [await version(handler)]
    for table in TABLES:
        for write in (f"DELETE FROM {table}", f"TRUNCATE {table} CASCADE"):
            async with handler.engine.begin() as connection:
                await connection.execute(text(write))
            seen.append(await version(handler))
    assert len(set(seen)) == len(seen)
    async with handler.engine.begin() as connection:
        await connection.execute(text("INSERT INTO citizens (google_sub, full_name, session_version) VALUES ('g', '', 1)"))
        await connection.execute(text("DELETE FROM citizens"))
    async with handler.engine.connect() as connection:
        await connection.execute(text("DELETE FROM decisions"))
        await connection.rollback()
    assert await version(handler) == seen[-1]


async def test_a_writer_without_a_search_path(handler):  # noqa: F811
    """As every load of data alone is."""
    before = await version(handler)
    async with handler.engine.begin() as connection:
        await connection.execute(text("SET LOCAL search_path = ''"))
        await connection.execute(text("DELETE FROM public.decisions"))
    assert await version(handler) != before


async def test_a_part_that_was_undone_does_not_hide_the_rest(handler):  # noqa: F811
    before = await version(handler)
    async with handler.engine.begin() as connection:
        part = await connection.begin_nested()
        await connection.execute(text("DELETE FROM decisions"))
        await part.rollback()
        await connection.execute(text("DELETE FROM roles"))
    assert await version(handler) != before


async def test_two_who_write_do_not_wait_or_hide_each_other(handler):  # noqa: F811
    async with handler.engine.connect() as slow, handler.engine.connect() as fast:
        await slow.execute(text("DELETE FROM decisions"))
        await asyncio.wait_for(fast.execute(text("DELETE FROM decisions")), 5)
        await fast.commit()
        between = await version(handler)
        await slow.commit()
    assert await version(handler) != between


async def test_every_writer_shows_at_once(owner, handler, lists, monkeypatch):  # noqa: F811
    async def at_once(_):
        pass
    monkeypatch.setattr(knesset, "asyncio", type("A", (), {**vars(asyncio), "sleep": staticmethod(at_once)}))
    # They need more laws than this feed has.
    monkeypatch.setattr("app.trends.CHARTS", ())
    feed = Feed()

    def client():
        return httpx.AsyncClient(transport=httpx.MockTransport(feed.answer))
    await all_of(owner)
    await feed.sync()
    await shows(owner, "חוק 7")

    feed.roles.append(Feed.role(11, 57, DutyDesc="שרת הבריאות", GovMinistryID=6, GovMinistryName="משרד הבריאות", GovernmentNum=37))
    await run_roles(client())
    await shows(owner, "שרת הבריאות")

    real = feed.rows
    monkeypatch.setattr(feed, "rows", lambda name, filter_: {
        "KNS_IsraelLawClassificiation": [{"Id": 1, "IsraelLawID": 1, "ClassificiationDesc": "מיסוי"}],
        "KNS_LawBinding": [{"Id": 1, "LawID": 5, "IsraelLawID": 1, "BindingType": 6012, "AmendmentType": 6010}],
    }.get(name) or real(name, filter_))
    assert "'domains'" not in str(await all_of(owner))
    await run_subjects(client())
    await shows(owner, "'domains'")

    await add(owner, handler, "5001", "חוק חדש")
    await shows(owner, "חוק חדש")
    assert (await owner.put("/api/laws/by-bill/5001/domains", json={"domains": ["justice"]})).status_code == 200
    await shows(owner, "justice")
    # Only one that the Knesset's list doesn't have can be removed.
    async with handler.engine.begin() as connection:
        await connection.execute(text("UPDATE decisions SET confirmed = false WHERE external_id = '5001'"))
    assert "חוק חדש" not in str(await all_of(owner))
    before = await version(handler)
    assert (await owner.delete("/api/laws/by-bill/5001")).status_code == 204
    assert await version(handler) != before

    async with handler.session() as db:
        law = await db.scalar(select(Decision).where(Decision.external_id == "3").options(
            selectinload(Decision.domain_rows), selectinload(Decision.tags)))
        apply_analysis(law, Accepted(LawAnalysis(plain_summary="במילים שלנו", domains=[], tags=[
            TagDraft(axis="economy", direction=1, explanation="הסבר", quote="תקציר")]), "m", dropped=[]))
        await db.commit()
    await shows(owner, "במילים שלנו")


@pytest.mark.skipif(not shutil.which("pg_restore"), reason="pg_dump and pg_restore are not on the PATH")
async def test_a_load_shows_at_once(owner, handler, name, tmp_path):  # noqa: F811
    """As on Render: a dump of one database into another, while the site runs."""
    server = SERVER.replace("+asyncpg", "")

    def run(*command):
        subprocess.run(command, check=True, capture_output=True)

    def load():
        run("pg_restore", "--clean", "--if-exists", "--single-transaction", "--no-owner", "-d", f"{server}/{name}", tmp_path / "dump")

    def dump(*more):
        run("pg_dump", "-Fc", *more, "-f", tmp_path / "dump", f"{server}/{name}")
    await add(owner, handler, "5001", "חוק חדש")
    dump()
    await add(owner, handler, "5002", "אחרי הגיבוי")
    assert len((await owner.get("/api/laws")).json()) == 2
    load()
    assert [law["title"] for law in (await owner.get("/api/laws")).json()] == ["חוק חדש"]
    # And the next change is still noticed.
    await add(owner, handler, "5003", "אחרי הטעינה")
    await shows(owner, "אחרי הטעינה")
    # Without the version nothing may be kept.
    dump("--exclude-table-data=data_version")
    load()
    assert await version(handler) == ()
    await shows(owner, "אחרי הטעינה")


async def test_a_change_while_it_is_built(owner, handler, monkeypatch):  # noqa: F811
    """What was built before the change is not kept as if it were after it."""
    one = next(one for one in kept.ALL if one.name == "list_laws")
    real, wrote = one.make, []

    async def make(db):
        if not wrote:
            wrote.append(await asyncio.to_thread(asyncio.run, write()))
        return await real(db)

    async def write():
        other = DatabaseHandler(handler.config)
        async with other.engine.begin() as connection:
            await connection.execute(text(
                "INSERT INTO decisions (source, external_id, title, term, source_url, documents, awaiting_check, confirmed)"
                " VALUES ('knesset_law', '1', 'באמצע הבנייה', 25, 'https://x', '[]', false, true)"))
        await other.dispose()
        return True
    monkeypatch.setattr(one, "make", make)
    assert (await owner.get("/api/laws")).json() == []
    assert [law["title"] for law in (await owner.get("/api/laws")).json()] == ["באמצע הבנייה"]


async def test_many_at_once_build_once_and_leave_room_for_others(owner, handler, built, monkeypatch):  # noqa: F811
    one = next(one for one in kept.ALL if one.name == "list_laws")
    real = one.make

    async def slow(db):
        await asyncio.sleep(1)
        return await real(db)
    monkeypatch.setattr(one, "make", slow)
    many = [asyncio.create_task(owner.get("/api/laws")) for _ in range(60)]
    await asyncio.sleep(0.3)
    assert (await asyncio.wait_for(owner.get("/api/ready"), 0.5)).json()["database"] is True
    assert {(await one).status_code for one in many} == {200} and built == ["list_laws"]


async def test_what_is_sent(owner, handler, built):  # noqa: F811
    await add(owner, handler, "5001", "חוק חדש")
    await kept.build_all()
    assert len(built) == len(LISTS)
    for path in LISTS:
        async with owner.stream("GET", path, headers={"Accept-Encoding": "gzip"}) as packed:
            raw = b"".join([part async for part in packed.aiter_raw()])
        plain = await owner.get(path, headers={"Accept-Encoding": "identity"})
        assert packed.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
        assert gzip.decompress(raw) == plain.content
        assert packed.headers["vary"] == plain.headers["vary"] == "Accept-Encoding"
        again = await owner.get(path, headers={"If-None-Match": plain.headers["etag"]})
        assert (again.status_code, again.content) == (304, b"")
    assert len(built) == len(LISTS)


async def test_a_failure_ahead_leaves_it_to_the_first_who_asks(owner, monkeypatch, caplog):  # noqa: F811
    one = next(one for one in kept.ALL if one.name == "list_laws")
    real = one.make

    async def fails(db):
        raise ValueError("secret detail")
    monkeypatch.setattr(one, "make", fails)
    await kept.build_all()
    assert "Could not build list_laws ahead: ValueError" in caplog.text and "secret" not in caplog.text
    monkeypatch.setattr(one, "make", real)
    assert (await owner.get("/api/laws")).status_code == 200
