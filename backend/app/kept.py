"""Keeps the large answers that are the same for everybody ready, compressed, until the data changes.

The database itself says when it does: every table but the visitors' own has a trigger that changes
`data_version` in the same transaction (migration 0019). So no writer can forget it, and a change
shows at the next request.

Never use this for an answer that depends on the visitor, or on what day it is.
"""

import asyncio
import gzip
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from fastapi import Depends, Request, Response
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import DatabaseHandler, get_db, get_db_handler
from .models import DataVersion

log = logging.getLogger(__name__)

Version = tuple[tuple[int, str], ...]


async def data_version(db: AsyncSession) -> Version:
    """Differs whenever the data does. Empty: unknown, so nothing may be kept."""
    rows = await db.execute(select(DataVersion.writer, DataVersion.value).order_by(DataVersion.writer))
    return tuple((writer, str(value)) for writer, value in rows)


@dataclass
class Answer:
    version: Version
    tag: str
    packed: bytes


@dataclass
class Kept:
    name: str
    make: Callable[[AsyncSession], Awaitable[object]]
    type: TypeAdapter | None
    answer: Answer | None = None
    # One builder at a time, however many ask.
    building: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def _build(self, db: AsyncSession) -> Answer:
        # Before the data: the other way round, a change in between would keep old data under the new version.
        version = await data_version(db)
        value = await self.make(db)
        if self.type:
            value = self.type.dump_python(value, mode="json")
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        # Weak, since the body can also be sent compressed.
        return Answer(version, f'W/"{hashlib.sha256(body).hexdigest()[:24]}"', gzip.compress(body, 9, mtime=0))

    async def _build_apart(self) -> Answer:
        """With a connection of its own, for a thread that has its own event loop."""
        handler = DatabaseHandler(get_db_handler().config)
        try:
            async with handler.session() as db:
                # One picture of the database for all the queries.
                await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                return await self._build(db)
        finally:
            await handler.dispose()

    async def ready(self, db: AsyncSession) -> Answer:
        version = await data_version(db)
        if not version:
            return await self._build(db)
        if self.answer and self.answer.version == version:
            return self.answer
        await db.rollback()  # Gives the connection back: those who wait must not use up all of them.
        async with self.building:
            # Again: whoever built while we waited may have built a newer one.
            version = await data_version(db)
            await db.rollback()
            if not self.answer or self.answer.version != version:
                started = time.monotonic()
                # In a thread, so that the site goes on answering meanwhile.
                self.answer = await asyncio.to_thread(asyncio.run, self._build_apart())
                log.info("Built %s in %.1f s", self.name, time.monotonic() - started)
            return self.answer


ALL: list[Kept] = []


def kept(type_: object = None):
    """For a route that gets only the database. Its value is sent as `type_`, or as it is."""
    def wrap(make: Callable[[AsyncSession], Awaitable[object]]):
        one = Kept(make.__name__, make, TypeAdapter(type_) if type_ else None)
        ALL.append(one)

        async def route(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
            answer = await one.ready(db)
            headers = {"ETag": answer.tag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
            if answer.tag in [known.strip() for known in request.headers.get("if-none-match", "").split(",")]:
                return Response(status_code=304, headers=headers)
            body = answer.packed
            # The same question as the compressing middleware asks, which leaves alone what is compressed.
            if "gzip" in request.headers.get("accept-encoding", ""):
                headers["Content-Encoding"] = "gzip"
            else:
                body = gzip.decompress(body)
            return Response(body, media_type="application/json", headers=headers)

        route.__name__, route.__doc__ = make.__name__, make.__doc__
        return route
    return wrap


async def build_all() -> None:
    """As the service starts, so the first visitor doesn't wait. What fails is built when it is asked for."""
    for one in ALL:
        try:
            async with get_db_handler().session() as db:
                await one.ready(db)
        except Exception as exc:  # noqa: BLE001
            log.error("Could not build %s ahead: %s", one.name, type(exc).__name__)
