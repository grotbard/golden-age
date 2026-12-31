"""The archive must see when the site asks the feed. The other half: archive/test_archive.py."""
import fcntl

import httpx

from app import feed_lock
from app.sync import run_sync
from app.votes import feed_client

from .test_sync import feed, lists  # noqa: F401


def held(path):
    if not path.exists():
        return False
    with path.open() as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


async def test_the_lock_is_held_while_the_site_asks(monkeypatch, tmp_path):
    path = tmp_path / "lock"
    monkeypatch.setattr(feed_lock, "FEED_LOCK", str(path))
    async with feed_client():
        async with feed_client():
            assert held(path)
        assert held(path), "another one still asks"
    assert not held(path)


async def test_the_daily_check_holds_it(feed, monkeypatch, tmp_path):  # noqa: F811
    path, seen = tmp_path / "lock", []
    monkeypatch.setattr(feed_lock, "FEED_LOCK", str(path))
    client = httpx.AsyncClient

    def answer(request):
        seen.append(held(path))
        return feed.answer(request)
    monkeypatch.setattr("app.votes.httpx.AsyncClient", lambda **_: client(transport=httpx.MockTransport(answer)))
    assert await run_sync()
    assert seen and all(seen) and not held(path)


async def test_the_site_asks_also_without_a_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(feed_lock, "FEED_LOCK", str(tmp_path / "no" / "lock"))
    async with feed_client() as client:
        assert not client.is_closed
