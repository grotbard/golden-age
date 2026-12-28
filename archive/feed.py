"""Asks the Knesset's public feed, one request at a time. It only reads."""

import asyncio
import fcntl
import os
import xml.etree.ElementTree as ET
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

ISRAEL = ZoneInfo("Asia/Jerusalem")
FEED = "https://knesset.gov.il/OdataV4/ParliamentInfo"
# The most rows that it gives at once.
PAGE = 100
# Seconds before every request, at least.
PAUSE = 1.5
# Before each new try after the feed's own error, a lost connection or half an answer. Then we stop.
TRIES = (10, 30, 60, 300, 900, 1800, 3600)
# While the site itself asks the feed, we don't. Seconds before we look again.
BUSY = 60
# The same wrong page so many times isn't an accident.
WRONG = 3
# It holds this file then: backend/app/feed_lock.py has the same one.
FEED_LOCK = "/tmp/golden-age-feed.lock"


class Stopped(Exception):
    """The read can't go on. What was read is saved."""


class Refused(Stopped):
    """The feed said no. We never ask again by ourselves, and never try to get around it."""


class TimeUp(Exception):
    """The hours in which we may ask are over. The same command goes on in the next ones."""


class NoSuchTable(Exception):
    """Its own description names the table, but there is nothing at its address."""


@dataclass(frozen=True)
class Table:
    name: str
    # The fields that tell a row from the others, in order.
    key: tuple[str, ...]
    # {field: its type in the feed's words}
    fields: dict[str, str] = field(hash=False)

    @property
    def by_number(self) -> bool:
        return len(self.key) == 1 and self.fields[self.key[0]] in ("Edm.Int16", "Edm.Int32", "Edm.Int64")


@dataclass(frozen=True)
class Page:
    # How many rows the feed has from here on, these included.
    left: int
    rows: list[dict]


def tables_of(description: bytes) -> list[Table]:
    """The feed's tables, from its own description ($metadata)."""
    try:
        root = ET.fromstring(description)
    except ET.ParseError as exc:
        raise Stopped("the feed's description of itself can't be read") from exc
    kinds, sets = {}, []
    for schema in root.iter():
        if not schema.tag.endswith("}Schema"):
            continue
        for kind in schema:
            if kind.tag.endswith("}EntityType"):
                kinds[f"{schema.get('Namespace')}.{kind.get('Name')}"] = (
                    [ref.get("Name") for ref in kind.iter() if ref.tag.endswith("}PropertyRef")],
                    {one.get("Name"): one.get("Type") for one in kind if one.tag.endswith("}Property")})
        sets += [(one.get("Name"), one.get("EntityType")) for one in schema.iter() if one.tag.endswith("}EntitySet")]
    tables = []
    for name, kind in sets:
        key, fields = kinds.get(kind, ([], {}))
        if not name.isidentifier() or not key or not set(key) <= fields.keys():
            raise Stopped(f"the feed's description has a table that we don't understand: {name}")
        tables.append(Table(name, tuple(key), fields))
    if not tables:
        raise Stopped("the feed's description names no table")
    return tables


def written(value: object, kind: str) -> str:
    """A value as the feed's questions want it."""
    return "'" + str(value).replace("'", "''") + "'" if kind == "Edm.String" else str(value)


def after(table: Table, place: list) -> str:
    """The rows after a place. Going on by the key costs the same however deep we are."""
    if len(table.key) > 1:
        # It would take a filter with `or`, and the feed once refused one.
        raise Stopped(f"{table.name}: its rows have a key of several fields, and we can't go on after one")
    return f"{table.key[0]} gt {written(place[0], table.fields[table.key[0]])}"


def the_site_asks() -> bool:
    """Only on this computer. The archive has no right to read the site's database, which knows more."""
    try:
        file = os.open(FEED_LOCK, os.O_RDWR | os.O_NOFOLLOW)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(file)


def within(hours: tuple[int, int] | None, hour: int) -> bool:
    """`hours`: from the first to the second, also over midnight."""
    if not hours:
        return True
    first, end = hours
    return first <= hour < end if first < end else hour >= first or hour < end


class Feed:
    def __init__(self, client: httpx.AsyncClient, *, wait: Callable[[float], Awaitable] = asyncio.sleep,
                 busy: Callable[[], bool] = the_site_asks, failed: Callable[[str], Awaitable] | None = None,
                 pause: float = PAUSE, hours: tuple[int, int] | None = None, clock: Callable[[], datetime] = lambda: datetime.now(ISRAEL)):
        self.client, self.wait, self.busy, self.failed = client, wait, busy, failed
        self.pause, self.hours, self.clock = max(pause, PAUSE), hours, clock
        self.requests = 0

    async def tables(self) -> list[Table]:
        return await self._ask("$metadata", {}, lambda answer: tables_of(answer.content))

    async def page(self, table: Table, *, place: list | None = None, only: str | None = None, last_first: bool = False,
                   size: int = PAGE, fields: list[str] | None = None) -> Page:
        """Rows in the order of the key. `fields`: only these; None asks for all, also those that are new to us.

        The feed's keys aren't always unique. So a page that isn't the last comes without the rows of its
        last key: another row with it may be on the next page, and going on after the key would miss it."""
        filters = [f"({one})" for one in (only, place and after(table, place)) if one]
        query = {"$orderby": ",".join(f"{k} desc" if last_first else k for k in table.key), "$top": str(size), "$count": "true"}
        if filters:
            query["$filter"] = " and ".join(filters)
        if fields:
            query["$select"] = ",".join(fields)

        def read(answer: httpx.Response) -> Page:
            try:
                said = answer.json()
                page = Page(int(said["@odata.count"]), said["value"])
                keys = [tuple(row[k] for k in table.key) for row in page.rows]
            except (ValueError, KeyError, TypeError) as exc:
                raise Refused(f"{table.name}: the answer isn't a page of the feed") from exc
            wrong = len(keys) != min(page.left, size)
            if table.by_number:
                wrong |= keys != sorted(keys, reverse=last_first) or bool(place and keys and keys[0][0] <= place[0])
            if wrong or (place and tuple(place) in keys):
                raise ValueError(f"a wrong page, {len(keys)} rows of {page.left}")
            if size == PAGE and page.left > size:
                page = Page(page.left, [row for row, key in zip(page.rows, keys) if key != keys[-1]])
                if not page.rows:
                    raise Stopped(f"{table.name}: {size} rows have the same key")
            return page
        return await self._ask(table.name, query, read)

    async def _ask[T](self, path: str, query: dict[str, str], read: Callable[[httpx.Response], T]) -> T:
        wrong = 0
        for pause in (*TRIES, None):
            while self.busy():
                await self.wait(BUSY)
            await self.wait(self.pause)
            if not within(self.hours, self.clock().hour):
                raise TimeUp
            self.requests += 1
            try:
                answer = await self.client.get(f"{FEED}/{path}", params=query)
                if answer.status_code < 500:
                    if answer.status_code == 404:
                        raise NoSuchTable(path)
                    if answer.status_code != 200:
                        raise Refused(f"{path}: refused, status {answer.status_code}")
                    return read(answer)
                problem = f"status {answer.status_code}"
            except httpx.TransportError as exc:
                problem = type(exc).__name__
            except ValueError as exc:
                problem, wrong = str(exc), wrong + 1
            if self.failed:
                await self.failed(f"{path}: {problem}")
            if pause is None or wrong == WRONG:
                raise Stopped(f"{path}: {problem}, {wrong if wrong == WRONG else len(TRIES) + 1} times")
            print(f"{path}: {problem}, again in {pause} s", flush=True)
            await self.wait(pause)
        raise AssertionError
