"""The copy of the archive, and the proof that it can be brought back."""

import asyncpg
import pytest

import dump
from test_archive import LATER


async def databases(address):
    db = await asyncpg.connect(address)
    try:
        return await db.fetchval("SELECT count(*) FROM pg_database WHERE datname LIKE 'archive_restore_%'")
    finally:
        await db.close()


async def test_a_copy_can_be_brought_back(do, feed, address, tmp_path, capsys):
    await do("first")
    feed.rows("KNS_Vote")[0] |= {"Name": "אחר", "LastUpdatedDate": LATER}
    await do("new")
    file = await dump.dump(address, tmp_path, True)
    said = capsys.readouterr().out
    assert "all equal" in said and "NOT PROVEN" not in said and [*tmp_path.iterdir()] == [file]
    assert file.stat().st_mode & 0o077 == 0 and await databases(address) == 0


async def test_a_copy_that_differs_fails_and_is_not_kept(do, sql, address, tmp_path, monkeypatch):
    await do("first")
    real = dump.run

    def run(*command):
        real(*command)
        if command[0] == "pg_restore":
            real("psql", "--quiet", "--dbname", command[command.index("--dbname") + 1], "--command", """UPDATE feed."KNS_Vote" SET row = '{}' WHERE id = 3""")
    monkeypatch.setattr(dump, "run", run)
    with pytest.raises(dump.Failed, match="differs in feed.KNS_Vote$"):
        await dump.dump(address, tmp_path, True)
    assert [*tmp_path.iterdir()] == [] and await databases(address) == 0


async def test_a_copy_that_isnt_proven_removes_nothing(do, address, tmp_path, monkeypatch):
    await do("tables")
    name = address.rsplit("/", 1)[1]
    proven = await dump.dump(address, tmp_path, True)
    assert proven.name.startswith(f"{name}-") and proven.name.endswith(".proven.dump")
    old = [tmp_path / f"{name}-2020010{day}-000000{kind}.dump" for day in range(1, 7) for kind in ("", ".proven")]
    for one in old:
        one.touch()
    new = await dump.dump(address, tmp_path, False)
    assert {*tmp_path.iterdir()} == {proven, new, *old} and "proven" not in new.name

    def fails(*command):
        raise dump.Failed("no")
    monkeypatch.setattr(dump, "run", fails)
    with pytest.raises(dump.Failed):
        await dump.dump(address, tmp_path, True)
    assert {*tmp_path.iterdir()} == {proven, new, *old}, "nor does a proof that failed"


async def test_a_proven_copy_removes_the_old_ones_of_its_own_database(do, address, tmp_path):
    await do("tables")
    name = address.rsplit("/", 1)[1]
    others = [tmp_path / one for one in (f"other-{name}-20200101-000000.dump", f"{name}x-20200101-000000.proven.dump", f"{name}-mine.dump")]
    others += [tmp_path / f"other-2020010{day}-000000.proven.dump" for day in range(1, 7)]
    ours = {kind: [tmp_path / f"{name}-2020010{day}-000000{kind}.dump" for day in range(1, 7)] for kind in ("", ".proven")}
    for one in others + ours[""] + ours[".proven"]:
        one.touch()
    new = await dump.dump(address, tmp_path, True)
    assert {*tmp_path.iterdir()} == {new, *others, *ours[""][-4:], *ours[".proven"][-3:]}


async def test_where_it_refuses(do, address, tmp_path):
    with pytest.raises(dump.Failed, match="no archive"):
        await dump.dump(address, tmp_path, False)
    await do("tables")
    (tmp_path / ".git").mkdir()
    (tmp_path / "in").mkdir()
    with pytest.raises(dump.Failed, match="inside a repository"):
        await dump.dump(address, tmp_path / "in", False)
    db = await asyncpg.connect(address)
    await db.execute("SELECT pg_advisory_lock($1)", dump.LOCK)
    (tmp_path / ".git").rmdir()
    with pytest.raises(dump.Failed, match="another command"):
        await dump.dump(address, tmp_path, False)
    await db.close()
