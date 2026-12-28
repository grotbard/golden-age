"""How the tables are read: the first time, every day, and all over again."""

import json
import random
import sqlite3
import time
from datetime import timedelta
from pathlib import Path

from clean import moment
from feed import PAGE, Feed, NoSuchTable, Stopped, Table
from store import Store

# A daily read goes back this much further than the last one.
OVERLAP = timedelta(days=2)
# In the trial a table of up to this many pages is read whole.
SMALL = 5
# Seconds before every request of a comparison, at least.
VERIFY_PAUSE = 3
VERIFY_ROWS = 5


def pages_of(rows: int | None) -> int:
    # A page that isn't the last keeps one row less: see Feed.page.
    return max(1, 1 - (-((rows or 0) - PAGE) // (PAGE - 1)))


class Reader:
    def __init__(self, store: Store, feed: Feed):
        self.store, self.feed = store, feed

    async def describe(self) -> None:
        for one in await self.store.know(await self.feed.tables()):
            print(one)
        await self.store.check_what_is_left_out()

    async def _go_on(self, table: Table, one, *, pages: int | None = None):
        """From the place that was saved, to the end or for so many pages."""
        only = f"LastUpdatedDate ge {one['since']:%Y-%m-%dT%H:%M:%SZ}" if one["since"] else None
        fields, done = self.store.fields(table), 0
        while pages is None or done < pages:
            begun = time.monotonic()
            page = await self.feed.page(table, place=one["place"], only=only, fields=fields)
            whole = one["kind"] == "all" and one["place"] is None
            one, done = await self.store.save(table, one, page, time.monotonic() - begun), done + 1
            if whole:
                await self.store.counted(table.name, page.left)
            left = page.left - len(page.rows)
            print(f"{table.name}: page {one['pages']}, {left} rows to go", flush=True)
            if not left or one["pages"] == one["most_pages"]:
                counted = None
                if one["kind"] != "sample" and not (whole and not left):
                    # As it is now, since a long read began long ago.
                    counted = (await self.feed.page(table, size=1, fields=fields)).left
                await self.store.end(one, counted)
                return one
        return one

    async def _chosen(self, only: list[str] | None) -> list[Table]:
        tables = await self.store.tables()
        if unknown := set(only or ()) - {table.name for table in tables}:
            raise Stopped(f"no such table, or not one that may be read: {', '.join(sorted(unknown))}")
        return [table for table in tables if not only or table.name in only]

    async def first(self, only: list[str] | None = None) -> None:
        """Every table that wasn't read to its end yet, from where it stopped."""
        for table in await self._chosen(only):
            if not await self.store.last_whole_read(table.name):
                await self._whole(table)

    async def again(self, only: list[str] | None = None) -> None:
        """Whole tables again: finds what disappeared, and what changed without a new date."""
        for table in await self._chosen(only):
            if await self.store.last_whole_read(table.name):
                await self._whole(table)
            else:
                print(f"{table.name}: not read to its end yet, so there is nothing to compare")

    async def _whole(self, table: Table) -> None:
        if await self.store.open_pass(table.name, "since"):
            raise Stopped(f"{table.name}: finish its daily read first, with `new`")
        try:
            await self._go_on(table, await self.store.open_pass(table.name, "all") or await self.store.begin(table.name, "all"))
        except NoSuchTable:
            await self._nothing_there(table)

    async def _nothing_there(self, table: Table) -> None:
        print(f"{table.name}: nothing at its address")
        await self.store.missing(table.name)

    async def new(self, only: list[str] | None = None) -> None:
        """What the feed says was updated since the last read."""
        for table in await self._chosen(only):
            if "LastUpdatedDate" not in table.fields:
                print(f"{table.name}: has no dates, so only `again` can find what changed")
            elif not await self.store.last_whole_read(table.name) or await self.store.open_pass(table.name, "all"):
                print(f"{table.name}: a whole read isn't finished")
            else:
                try:
                    one = await self.store.open_pass(table.name, "since")
                    if not one:
                        last = await self.store.db.fetchval(
                            "SELECT max(begun_at) FROM archive.passes WHERE name = $1 AND kind <> 'sample' AND ended_at IS NOT NULL", table.name)
                        one = await self.store.begin(table.name, "since", since=last - OVERLAP)
                    await self._go_on(table, one)
                except NoSuchTable:
                    await self._nothing_there(table)

    # The trial

    async def trial(self, most: int) -> None:
        """At most so many pages of rows: the small tables whole, and the others at their start, middle
        and end, since rows of other years can be of another size. Goes on if it was stopped."""
        async def spent() -> int:
            return await self.store.db.fetchval("SELECT coalesce(sum(pages), 0) FROM archive.passes WHERE kind <> 'file'")

        small, large = [], []
        for table in await self.store.tables():
            if await self.store.last_whole_read(table.name):
                continue
            try:
                if not await self.store.open_pass(table.name, "all"):
                    if await spent() >= most:
                        break
                    await self._go_on(table, await self.store.begin(table.name, "all"), pages=1)
            except NoSuchTable:
                await self._nothing_there(table)
                await self.store.db.execute("DELETE FROM archive.passes WHERE name = $1 AND pages = 0", table.name)
                continue
            counted = await self.store.db.fetchval("SELECT counted FROM archive.tables WHERE name = $1", table.name)
            (small if pages_of(counted) <= SMALL else large).append(table)
        for table in small:
            if (one := await self.store.open_pass(table.name, "all")) and (rest := most - await spent()) > 0:
                await self._go_on(table, one, pages=rest)
        planned = {row["name"] for row in await self.store.db.fetch("SELECT DISTINCT name FROM archive.passes WHERE kind = 'sample'")}
        to_plan = [table for table in large if table.by_number and table.name not in planned]
        for n, table in enumerate(to_plan):
            promised = await self.store.db.fetchval(
                "SELECT coalesce(sum(most_pages - pages), 0) FROM archive.passes WHERE kind = 'sample' AND ended_at IS NULL")
            each = (most - await spent() - promised) // (2 * (len(to_plan) - n))
            if each < 1:
                continue
            last = (await self.feed.page(table, size=1, last_first=True, fields=self.store.fields(table))).rows[0][table.key[0]]
            async with self.store.db.transaction():
                for place in (last // 2, last * 95 // 100):
                    await self.store.begin(table.name, "sample", place=[place], most_pages=each)
        for table in large:
            while one := await self.store.open_pass(table.name, "sample"):
                await self._go_on(table, one)

    async def verify(self, pages: int) -> bool:
        """Pages of five rows at random places of random tables, against ours. The question is that of every read."""
        self.feed.pause = max(self.feed.pause, VERIFY_PAUSE)
        tables = {}
        for table in await self.store.tables():
            if table.by_number and await self.store.db.fetchval(f'SELECT EXISTS (SELECT FROM feed."{table.name}" WHERE gone_since IS NULL)'):
                tables[table] = bool(await self.store.last_whole_read(table.name))
        # As many tables as there can be.
        order = [table for _ in range(-(-pages // max(1, len(tables)))) for table in random.sample([*tables], len(tables))][:pages]
        equal = compared = done = 0
        try:
            for table in order:
                key, where = table.key[0], f'feed."{table.name}" WHERE gone_since IS NULL'
                start = await self.store.db.fetchval(
                    f"SELECT id FROM (SELECT id FROM {where} ORDER BY id OFFSET floor(random() * greatest(1, (SELECT count(*) FROM {where}) - {VERIFY_ROWS - 1})) LIMIT 1) x")
                mine = {row["id"]: row["row"] for row in await self.store.db.fetch(f"SELECT id, row FROM {where} AND id >= $1 ORDER BY id LIMIT {VERIFY_ROWS}", start)}
                page = await self.feed.page(table, place=[start - 1], size=VERIFY_ROWS, fields=self.store.fields(table))
                done += 1
                there = {row[key]: self.store.ours(table, row).row for row in page.rows}
                # Beyond the last of either side, the other one just goes further.
                last = min(max(mine), max(there, default=max(mine)) if len(page.rows) == VERIFY_ROWS else max(mine))
                wrong = []
                for id_ in sorted(id_ for id_ in mine.keys() | there.keys() if id_ <= last):
                    if id_ not in mine:
                        if not tables[table]:
                            continue
                        wrong.append(f"{id_} isn't here")
                    elif id_ not in there:
                        wrong.append(f"{id_} is gone from the feed")
                    elif differ := sorted(k for k in mine[id_] if there[id_].get(k, ...) != mine[id_][k]):
                        wrong.append(f"{id_} differs in {', '.join(differ)}")
                    else:
                        equal += 1
                    compared += 1
                lacking = sorted({k for id_ in mine.keys() & there.keys() for k in there[id_].keys() - mine[id_].keys()})
                print(f"{done}. {table.name} from {start}: {'; '.join(wrong) or 'equal'}"
                      + (f". Not compared, since our rows don't have them: {', '.join(lacking)}" if lacking else ""), flush=True)
        finally:
            print(f"{equal} of {compared} rows equal the feed, in {done} of {pages} pages")
        return bool(compared) and equal == compared


async def take_file(store: Store, path: Path) -> None:
    """The tables of a file that an earlier read made, without asking the feed. The file is only read."""
    file = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        for name, fields, counted, pages, begun, ended in file.execute(
                "SELECT name, fields, counted, pages, begun_at, ended_at FROM places").fetchall():
            if not name.isidentifier() or not ended:
                raise Stopped(f"{name}: the file didn't read it to its end")
            if not (table := await store.table(name)):
                raise Stopped(f"{name}: the feed's tables aren't known yet. First: `tables`")
            if await store.db.fetchval("SELECT count(*) FROM archive.passes WHERE name = $1", name):
                print(f"{name}: already has rows, left alone")
                continue
            await store.hold_back(table, set(fields.split(",")))
            rows = [(id_, store.ours(table, json.loads(row)), first, last, gone) for id_, row, first, last, gone in
                    file.execute(f"SELECT id, row, first_read_at, last_read_at, gone_since FROM {name}")]
            if len(rows) != counted:
                raise Stopped(f"{name}: the file has {len(rows)} rows of {counted}")
            out = store.out(name)
            async with store.db.transaction():
                await store.db.executemany(
                    f'INSERT INTO feed."{name}" VALUES ($1, $2, $3, $4, $5, $6, $7)',
                    [(id_, one.row, one.updated, moment(first), moment(last), moment(gone), one.hidden) for id_, one, first, last, gone in rows])
                for id_, one, *_ in rows:
                    for what in one.altered:
                        await store.problem(f"{name} {id_}: {what}")
                await store.db.execute(
                    "INSERT INTO archive.passes (name, kind, place, begun_at, ended_at, pages, new) VALUES ($1, 'file', $2, $3, $4, $5, $6)",
                    name, [max(row[0] for row in rows)] if rows else None, moment(begun), moment(ended), pages, len(rows))
                await store.db.execute("UPDATE archive.tables SET got = $2 WHERE name = $1", name, sorted(set(fields.split(",")) - out))
                await store.counted(name, counted, moment(ended))
            print(f"{name}: {len(rows)} rows")
    finally:
        file.close()
