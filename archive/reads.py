"""How the tables are read: the first time, every day, and all over again."""

import json
import sqlite3
import time
from datetime import timedelta
from pathlib import Path

from feed import PAGE, Feed, NoSuchTable, Stopped, Table, written
from clean import altered, clean, moment
from store import Store

# A daily read goes back this much further than the last one.
OVERLAP = timedelta(days=2)
# In the trial a table of up to this many pages is read whole.
SMALL = 5
# Conditions in one filter when rows are asked for by their keys. The feed took 9 and refused 27.
AT_ONCE = 9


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

    async def verify(self, rows: int) -> bool:
        """Random rows of ours against the feed, from as many tables as there are."""
        drawn, chosen = {}, []
        for table in await self.store.tables():
            ours = await self.store.db.fetch(
                f'SELECT row FROM feed."{table.name}" WHERE gone_since IS NULL ORDER BY random() LIMIT $1', rows)
            if ours:
                drawn[table] = [row["row"] for row in ours]
        while drawn and len(chosen) < rows:
            for table in [*drawn]:
                if len(chosen) < rows:
                    chosen.append((table, drawn[table].pop()))
                if not drawn[table]:
                    del drawn[table]
        equal, wrong, lacking = 0, [], {}
        for table in {table for table, _ in chosen}:
            mine = [row for one, row in chosen if one == table]
            each = max(1, AT_ONCE // len(table.key))
            for at in range(0, len(mine), each):
                part = {tuple(row[k] for k in table.key): row for row in mine[at:at + each]}
                page = await self.feed.page(table, only=self._these(table, [*part]), fields=self.store.fields(table))
                theirs = {tuple(row[k] for k in table.key): row for row in map(clean, page.rows)}
                for key, row in part.items():
                    if (now_there := theirs.get(key)) is None:
                        wrong.append(f"{table.name} {key}: gone from the feed")
                    elif differ := sorted(k for k in row if now_there.get(k, ...) != row[k]):
                        wrong.append(f"{table.name} {key}: {', '.join(differ)}")
                    else:
                        equal += 1
                    if now_there and (more := now_there.keys() - row.keys()):
                        lacking.setdefault(table.name, set()).update(more)
        print(f"{equal} of {len(chosen)} random rows equal the feed")
        for name, fields in sorted(lacking.items()):
            print(f"- {name}: not compared, since our rows don't have them yet: {', '.join(sorted(fields))}")
        for one in wrong:
            print(f"- {one}")
        return bool(chosen) and not wrong

    @staticmethod
    def _these(table: Table, keys: list[tuple]) -> str:
        return " or ".join("(" + " and ".join(f"{k} eq {written(v, table.fields[k])}" for k, v in zip(table.key, key)) + ")" for key in keys)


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
            rows = [(id_, json.loads(row), first, last, gone) for id_, row, first, last, gone in
                    file.execute(f"SELECT id, row, first_read_at, last_read_at, gone_since FROM {name}")]
            if len(rows) != counted:
                raise Stopped(f"{name}: the file has {len(rows)} rows of {counted}")
            out = store.left_out.get(name, frozenset())
            async with store.db.transaction():
                await store.db.executemany(
                    f'INSERT INTO feed."{name}" VALUES ($1, $2, $3, $4, $5, $6)',
                    [(id_, clean({k: v for k, v in row.items() if k not in out}), moment(row["LastUpdatedDate"]), moment(first), moment(last), moment(gone))
                     for id_, row, first, last, gone in rows])
                for id_, row, *_ in rows:
                    for what in altered(row):
                        await store.problem(f"{name} {id_}: {what}")
                await store.db.execute(
                    "INSERT INTO archive.passes (name, kind, place, begun_at, ended_at, pages, new) VALUES ($1, 'file', $2, $3, $4, $5, $6)",
                    name, [max(row[0] for row in rows)] if rows else None, moment(begun), moment(ended), pages, len(rows))
                await store.db.execute("UPDATE archive.tables SET got = $2 WHERE name = $1", name, sorted(set(fields.split(",")) - out))
                await store.counted(name, counted, moment(ended))
            print(f"{name}: {len(rows)} rows")
    finally:
        file.close()
