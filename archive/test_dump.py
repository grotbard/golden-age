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


async def test_only_the_last_four_stay_and_nothing_else_is_touched(do, address, tmp_path):
    await do("tables")
    for day in range(1, 6):
        (tmp_path / f"archive-2020010{day}-000000.dump").touch()
    (tmp_path / "archive-mine.dump").touch()
    await dump.dump(address, tmp_path, False)
    names = sorted(one.name for one in tmp_path.iterdir())
    assert len(names) == 5 and names[0] == "archive-20200103-000000.dump" and "archive-mine.dump" in names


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
