"""The archive's own database.

`feed` has one table for each of the feed's, all of one shape, with the row as the feed gives it. So a
field that is new to the feed is kept without a change here. `archive` has what we know about them.
"""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

import asyncpg

from clean import altered, clean, moment
from feed import Page, Stopped, Table
from private import hidden

# If more of a table than this seems gone at once, nothing is marked.
MOST_GONE = 0.01
# One command at a time works on an archive.
LOCK = 7268

OURS = """
CREATE SCHEMA archive;
CREATE SCHEMA feed;
CREATE TABLE archive.tables (
    name text PRIMARY KEY,
    key text[] NOT NULL,
    fields jsonb NOT NULL,          -- {field: type}, as the feed describes them
    found_at timestamptz NOT NULL,
    ever text[] NOT NULL,           -- every field that they ever described, or that a row came with
    got text[] NOT NULL DEFAULT '{}', -- the fields that rows really came with
    new_fields text[] NOT NULL DEFAULT '{}', -- since a person last looked: not kept until then
    gone_since timestamptz,         -- the description doesn't name it any more
    missing_at timestamptz,         -- it does, but there is nothing at its address
    counted bigint,                 -- the rows that the feed said it has, and when
    counted_at timestamptz,
    held_back bigint                -- seemed gone at once: too many to believe
);
CREATE TABLE archive.passes (       -- one read of one table
    id serial PRIMARY KEY,
    name text NOT NULL REFERENCES archive.tables,
    kind text NOT NULL CHECK (kind IN ('all', 'since', 'sample', 'file')),
    since timestamptz,
    place jsonb,                    -- the key of the last row that was saved
    most_pages int,
    begun_at timestamptz NOT NULL,
    ended_at timestamptz,
    pages int NOT NULL DEFAULT 0,
    seconds float NOT NULL DEFAULT 0,
    new bigint NOT NULL DEFAULT 0,
    changed bigint NOT NULL DEFAULT 0,
    silent bigint NOT NULL DEFAULT 0,   -- of those: without a new LastUpdatedDate
    filled bigint NOT NULL DEFAULT 0,   -- only had new fields
    returned bigint NOT NULL DEFAULT 0,
    repeated bigint NOT NULL DEFAULT 0, -- the same row under the same key again, kept once
    gone bigint NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX one_open_pass ON archive.passes (name) WHERE ended_at IS NULL AND kind IN ('all', 'since');
CREATE TABLE archive.versions (     -- what a row said before it changed
    id bigserial PRIMARY KEY,
    name text NOT NULL,
    row_id text NOT NULL,
    row jsonb NOT NULL,
    last_updated timestamptz,
    first_read_at timestamptz NOT NULL,
    last_read_at timestamptz NOT NULL,
    replaced_at timestamptz NOT NULL
);
CREATE INDEX ON archive.versions (name, row_id);
CREATE TABLE archive.never_asked (name text PRIMARY KEY); -- of those tables, the ones that the feed has or had
CREATE TABLE archive.problems (at timestamptz NOT NULL, what text NOT NULL);
"""


@dataclass(frozen=True)
class Ours:
    """A row as we keep it. What isn't kept is gone from here on."""
    row: dict
    updated: datetime | None
    # The fields where a sign stands for a number of nine digits.
    hidden: list[str]
    # What else isn't as it came.
    altered: list[str]


def now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, db: asyncpg.Connection, left_out: dict[str, frozenset[str]], never: frozenset[str], may_read: frozenset[str], known: dict[str, list[str]]):
        self.db, self.left_out, self.never, self.may_read = db, left_out, never, may_read - never
        self.known, self.held = known, {}

    @classmethod
    async def open(cls, address: str, left_out: dict[str, frozenset[str]], never: frozenset[str], may_read: frozenset[str], known: dict[str, list[str]]) -> "Store":
        db = await asyncpg.connect(address)
        try:
            await db.set_type_codec("jsonb", encoder=lambda value: json.dumps(value, ensure_ascii=False), decoder=json.loads, schema="pg_catalog")
            if not await db.fetchval("SELECT pg_try_advisory_lock($1)", LOCK):
                raise Stopped("another command is working on this archive")
            if not await db.fetchval("SELECT to_regclass('archive.passes') IS NOT NULL"):
                # So a wrong address can't put the archive into the site's database.
                if await db.fetchval("SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"):
                    raise Stopped("this database has other tables, and the archive needs one of its own")
                async with db.transaction():
                    await db.execute(OURS)
            store = cls(db, left_out, never, may_read, known)
            await store._remove_what_is_left_out()
            return store
        except BaseException:
            await db.close()
            raise

    async def close(self) -> None:
        await self.db.close()

    async def _remove_what_is_left_out(self) -> None:
        # Also of a table that the feed doesn't name any more.
        for table in await self.db.fetch(
                "SELECT name, key FROM archive.tables WHERE name = ANY($1::text[]) AND to_regclass(format('feed.%I', name)) IS NOT NULL", [*self.left_out]):
            name, fields = table["name"], self.left_out[table["name"]]
            if fields & set(table["key"]):
                raise Stopped(f"left_out.py: {name}: a field that tells its rows apart can't be left out")
            async with self.db.transaction():
                await self.db.execute(f'UPDATE feed."{name}" SET row = row - $1::text[] WHERE row ?| $1::text[]', [*fields])
                await self.db.execute("UPDATE archive.versions SET row = row - $2::text[] WHERE name = $1 AND row ?| $2::text[]", name, [*fields])
                await self.db.execute("UPDATE archive.tables SET got = ARRAY(SELECT unnest(got) EXCEPT SELECT unnest($2::text[])) WHERE name = $1", name, [*fields])

    async def check_what_is_left_out(self) -> None:
        """A misspelt name would leave nothing out, and the report would say that it did."""
        known = {row["name"]: row for row in await self.db.fetch("SELECT name, key, ever FROM archive.tables")}
        met = {row["name"] for row in await self.db.fetch("SELECT name FROM archive.never_asked")}
        if unknown := (self.never - met) | (self.may_read - known.keys()):
            raise Stopped(f"left_out.py: the feed has no table {', '.join(sorted(unknown))}")
        if stored := self.never & known.keys():
            raise Stopped(f"left_out.py: the archive already has {', '.join(sorted(stored))}. A person must remove what is stored")
        for name, fields in self.left_out.items():
            if name not in known:
                raise Stopped(f"left_out.py: the feed has no table {name}")
            if unknown := fields - set(known[name]["ever"]):
                raise Stopped(f"left_out.py: {name} has no field {', '.join(sorted(unknown))}")
            if fields & set(known[name]["key"]):
                raise Stopped(f"left_out.py: {name}: a field that tells its rows apart can't be left out")

    async def problem(self, what: str) -> None:
        await self.db.execute("INSERT INTO archive.problems VALUES ($1, $2)", now(), what)

    # Tables

    async def know(self, tables: list[Table], *, all_of_them: bool = True) -> list[str]:
        """Save what the feed's description says. Returns what is new in it."""
        met = [(table.name,) for table in tables if table.name in self.never]
        await self.db.executemany("INSERT INTO archive.never_asked VALUES ($1) ON CONFLICT DO NOTHING", met)
        tables = [table for table in tables if table.name not in self.never]
        news, first = [], not await self.db.fetchval("SELECT count(*) FROM archive.tables")
        known = {table.name: table for table in await self.tables(all_of_them=True)}
        async with self.db.transaction():
            for table in tables:
                if old := known.get(table.name):
                    if old.key != table.key:
                        raise Stopped(f"{table.name}: the feed tells its rows apart by other fields now")
                    if old.fields != table.fields:
                        news += [f"{table.name}: {'a new field, held back until a person looks:' if field in table.fields else 'no longer has the field'} {field}"
                                 for field in sorted(old.fields.keys() ^ table.fields.keys())]
                        await self.hold_back(table, table.fields.keys())
                elif table.name not in self.may_read:
                    news.append(f"{table.name}: a table that nobody has let in, so it isn't read")
                elif not first:
                    news.append(f"{table.name}: a new table")
                await self.db.execute(
                    "INSERT INTO archive.tables AS t (name, key, fields, ever, found_at) VALUES ($1, $2, $3, $5, $4)"
                    " ON CONFLICT (name) DO UPDATE SET fields = excluded.fields, gone_since = NULL,"
                    " ever = ARRAY(SELECT unnest(t.ever) UNION SELECT unnest(excluded.ever) ORDER BY 1)",
                    table.name, [*table.key], table.fields, now(), [*table.fields])
                if table.name not in known and table.name in self.known:
                    # In a new archive too, only what a person saw is kept.
                    await self.db.execute("UPDATE archive.tables SET new_fields = $2 WHERE name = $1",
                                          table.name, sorted(table.fields.keys() - {*self.known[table.name], *table.key}))
                if table.name in self.may_read:
                    await self.db.execute(
                        f'CREATE TABLE IF NOT EXISTS feed."{table.name}" (id {"bigint" if table.by_number else "text"} PRIMARY KEY, row jsonb NOT NULL,'
                        " last_updated timestamptz, first_read_at timestamptz NOT NULL, last_read_at timestamptz NOT NULL, gone_since timestamptz,"
                        " changed_by_us text[] NOT NULL DEFAULT '{}')")
            if all_of_them:
                gone = await self.db.fetch(
                    "UPDATE archive.tables SET gone_since = $2 WHERE name <> ALL($1::text[]) AND gone_since IS NULL RETURNING name",
                    [table.name for table in tables], now())
                news += [f"{row['name']}: the feed doesn't name this table any more" for row in gone]
        for one in news:
            await self.problem(one)
        return news

    async def tables(self, *, all_of_them: bool = False) -> list[Table]:
        """Those that may be read, or also those that nobody has let in."""
        rows = await self.db.fetch(
            "SELECT * FROM archive.tables WHERE gone_since IS NULL AND ($1 OR name = ANY($2::text[])) ORDER BY name", all_of_them, [*self.may_read])
        self.held = {row["name"]: frozenset(row["new_fields"]) for row in rows}
        return [Table(row["name"], tuple(row["key"]), row["fields"]) for row in rows]

    async def hold_back(self, table: Table, fields) -> None:
        """Those of the fields that we never met wait for a person."""
        await self.db.execute(
            "UPDATE archive.tables SET ever = ARRAY(SELECT unnest(ever) UNION SELECT unnest($2::text[]) ORDER BY 1),"
            " new_fields = ARRAY(SELECT unnest(new_fields) UNION (SELECT unnest($2::text[]) EXCEPT SELECT unnest(ever)) ORDER BY 1)"
            " WHERE name = $1 AND NOT ever @> $2::text[]", table.name, [*fields])
        self.held[table.name] = frozenset(await self.db.fetchval("SELECT new_fields FROM archive.tables WHERE name = $1", table.name))

    def out(self, name: str) -> frozenset[str]:
        """The fields that aren't kept: left out for good, or until a person looked."""
        return self.left_out.get(name, frozenset()) | self.held.get(name, frozenset())

    async def table(self, name: str) -> Table | None:
        return next((table for table in await self.tables() if table.name == name), None)

    def fields(self, table: Table) -> list[str] | None:
        """What to ask for: everything, unless something isn't kept."""
        out = self.out(table.name)
        return [field for field in table.fields if field not in out] if out else None

    async def counted(self, name: str, rows: int, at: datetime | None = None) -> None:
        await self.db.execute("UPDATE archive.tables SET counted = $2, counted_at = $3, missing_at = NULL WHERE name = $1", name, rows, at or now())

    async def missing(self, name: str) -> None:
        await self.db.execute("UPDATE archive.tables SET missing_at = $2 WHERE name = $1", name, now())

    # Reads

    async def begin(self, name: str, kind: str, *, since: datetime | None = None, place: list | None = None, most_pages: int | None = None) -> asyncpg.Record:
        return await self.db.fetchrow(
            "INSERT INTO archive.passes (name, kind, since, place, most_pages, begun_at) VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
            name, kind, since, place, most_pages, now())

    async def open_pass(self, name: str, kind: str) -> asyncpg.Record | None:
        return await self.db.fetchrow(
            "SELECT * FROM archive.passes WHERE name = $1 AND kind = $2 AND ended_at IS NULL ORDER BY id LIMIT 1", name, kind)

    async def last_whole_read(self, name: str) -> asyncpg.Record | None:
        return await self.db.fetchrow(
            "SELECT * FROM archive.passes WHERE name = $1 AND kind IN ('all', 'file') AND ended_at IS NOT NULL ORDER BY id DESC LIMIT 1", name)

    def ours(self, table: Table, row: dict) -> Ours:
        out = self.out(table.name)
        row = {k: v for k, v in row.items() if k not in out}
        kept, changed = hidden(clean(row), table.key)
        return Ours(kept, moment(row.get("LastUpdatedDate")), changed, altered(row))

    def _id(self, table: Table, row: dict) -> int | str:
        return row[table.key[0]] if table.by_number else json.dumps([row[k] for k in table.key], ensure_ascii=False)

    async def save(self, table: Table, one: asyncpg.Record, page: Page, seconds: float) -> asyncpg.Record:
        """The rows of a page and the place after it, together or not at all."""
        async with self.db.transaction():
            tally = await self._rows(table, page.rows, now())
            place = [clean(page.rows[-1][k]) for k in table.key] if page.rows else one["place"]
            return await self.db.fetchrow(
                "UPDATE archive.passes SET place = $2, pages = pages + 1, seconds = seconds + $3, new = new + $4, changed = changed + $5,"
                " silent = silent + $6, filled = filled + $7, returned = returned + $8, repeated = repeated + $9 WHERE id = $1 RETURNING *",
                one["id"], place, seconds, *(tally[k] for k in ("new", "changed", "silent", "filled", "returned", "repeated")))

    async def _rows(self, table: Table, rows: list[dict], at: datetime) -> Counter:
        tally, where = Counter(), f'feed."{table.name}"'
        # Also a field that the feed's description doesn't have.
        if strange := {k for row in rows for k in row} - table.fields.keys():
            await self.hold_back(table, strange)
        by_key: dict[int | str, list[Ours]] = {}
        for row in rows:
            one = self.ours(table, row)
            by_key.setdefault(self._id(table, one.row), []).append(one)
        kind = "bigint" if table.by_number else "text"
        had = {row["id"]: row for row in await self.db.fetch(f"SELECT * FROM {where} WHERE id = ANY($1::{kind}[])", [*by_key])}
        given = {}
        for id_, twins in by_key.items():
            # Of rows that differ, the one that we have, so that it doesn't change with every read.
            mine = given[id_] = min(twins, key=lambda one: (id_ not in had or one.row != had[id_]["row"], json.dumps(one.row, sort_keys=True)))
            tally["repeated"] += sum(one.row == mine.row for one in twins) - 1
            if other := sorted({k for one in twins for k in one.row if one.row[k] != mine.row.get(k, ...)}):
                await self.problem(f"{table.name} {id_}: the feed has different rows with this key, and only one is kept. They differ in {', '.join(other)}")
        fresh, seen, told = [], [], []
        for id_, one in given.items():
            row, updated, old = one.row, one.updated, had.get(id_)
            if old is None:
                tally["new"] += 1
                fresh.append((id_, row, updated, at, at, one.hidden))
                continue
            tally["returned"] += old["gone_since"] is not None
            if old["row"] == row:
                seen.append(id_)
                continue
            told.append(id_)
            # Else a new field in the feed would make a second copy of a whole table.
            if all(k in row and row[k] == v for k, v in old["row"].items()):
                tally["filled"] += 1
            else:
                tally["changed"] += 1
                tally["silent"] += row.get("LastUpdatedDate") == old["row"].get("LastUpdatedDate")
                await self.db.execute(
                    "INSERT INTO archive.versions (name, row_id, row, last_updated, first_read_at, last_read_at, replaced_at) VALUES ($1, $2, $3, $4, $5, $6, $7)",
                    table.name, str(id_), old["row"], old["last_updated"], old["first_read_at"], old["last_read_at"], at)
            await self.db.execute(
                f"UPDATE {where} SET row = $2, last_updated = $3, last_read_at = $4, gone_since = NULL, changed_by_us = $5 WHERE id = $1",
                id_, row, updated, at, one.hidden)
        await self.db.executemany(f"INSERT INTO {where} VALUES ($1, $2, $3, $4, $5, NULL, $6)", fresh)
        await self.db.execute(f"UPDATE {where} SET last_read_at = $2, gone_since = NULL WHERE id = ANY($1::{kind}[])", seen, at)
        for id_ in [*(row[0] for row in fresh), *told]:
            for what in given[id_].altered:
                await self.problem(f"{table.name} {id_}: {what}")
        got = sorted({field for one in given.values() for field in one.row})
        await self.db.execute(
            "UPDATE archive.tables SET got = ARRAY(SELECT unnest(got) UNION SELECT unnest($2::text[]) ORDER BY 1) WHERE name = $1 AND NOT got @> $2::text[]",
            table.name, got)
        return tally

    async def end(self, one: asyncpg.Record, counted: int | None) -> None:
        """After a whole read, what it didn't meet is gone from the feed."""
        where = f'feed."{one["name"]}"'
        async with self.db.transaction():
            gone = 0
            if one["kind"] == "all":
                here, unseen = await self.db.fetchrow(
                    f"SELECT count(*), count(*) FILTER (WHERE last_read_at < $1) FROM {where} WHERE gone_since IS NULL", one["begun_at"])
                too_many = unseen > here * MOST_GONE
                await self.db.execute("UPDATE archive.tables SET held_back = $2 WHERE name = $1", one["name"], unseen if too_many else None)
                if too_many:
                    await self.problem(f"{one['name']}: {unseen} of {here} rows seem gone at once, so none was marked")
                else:
                    gone = unseen
                    await self.db.execute(f"UPDATE {where} SET gone_since = $2 WHERE gone_since IS NULL AND last_read_at < $1", one["begun_at"], now())
            await self.db.execute("UPDATE archive.passes SET ended_at = $2, gone = $3 WHERE id = $1", one["id"], now(), gone)
            if counted is not None:
                await self.counted(one["name"], counted)

    async def really_gone(self, name: str, rows: int) -> None:
        """A person looked, and says that what the last whole read missed is gone."""
        table = await self.db.fetchrow("SELECT held_back FROM archive.tables WHERE name = $1", name)
        if not table or not table["held_back"]:
            raise Stopped(f"{name}: no rows are held back")
        if table["held_back"] != rows:
            raise Stopped(f"{name}: {table['held_back']} rows are held back, not {rows}")
        last = await self.last_whole_read(name)
        async with self.db.transaction():
            done = await self.db.fetch(
                f'UPDATE feed."{name}" SET gone_since = $2 WHERE gone_since IS NULL AND last_read_at < $1 RETURNING id', last["begun_at"], now())
            await self.db.execute("UPDATE archive.passes SET gone = $2 WHERE id = $1", last["id"], len(done))
            await self.db.execute("UPDATE archive.tables SET held_back = NULL WHERE name = $1", name)
            await self.problem(f"{name}: {len(done)} rows were marked as gone by hand")

    async def seen(self, name: str) -> None:
        """A person looked at the new fields of a table."""
        if not await self.db.fetchval("UPDATE archive.tables SET new_fields = '{}' WHERE name = $1 AND new_fields <> '{}' RETURNING name", name):
            raise Stopped(f"{name}: has no new fields")
        await self.problem(f"{name}: a person looked at the new fields")
