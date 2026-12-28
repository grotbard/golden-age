"""A stand-in for the feed, and a database for each test. Nothing here asks the real feed.

    GOLDEN_TEST_POSTGRES=postgresql+asyncpg://golden:golden@localhost:5440 ../backend/.venv/bin/python -m pytest -q
"""

import json
import os
import re
import secrets
from datetime import datetime

import asyncpg
import httpx
import pytest

import archive

SERVER = os.environ.get("GOLDEN_TEST_POSTGRES", "").replace("+asyncpg", "")
DAY = "2020-01-01T10:00:00+02:00"
NS = "http://docs.oasis-open.org/odata/ns/"


class StandIn:
    """Tables: {name: (key, {field: type}, rows)}. `wrong` has answers to give instead, by the number of the request."""

    def __init__(self):
        self.tables, self.wrong, self.asked, self.chosen = {}, {}, [], {}
        self.add("KNS_Vote", 250)
        self.add("KNS_Position", 3)

    def add(self, name, rows, **more):
        fields = {"Id": "Edm.Int32", "Name": "Edm.String", "LastUpdatedDate": "Edm.DateTimeOffset"} | more
        self.tables[name] = (("Id",), fields, [
            {f: 3 * n if f == "Id" else DAY if f == "LastUpdatedDate" else f"שורה {n}" for f in fields} for n in range(1, rows + 1)])

    def rows(self, name):
        return self.tables[name][2]

    def description(self):
        kinds = "".join(
            f'<EntityType Name="{name}"><Key>{"".join(f"""<PropertyRef Name="{k}"/>""" for k in key)}</Key>'
            + "".join(f'<Property Name="{f}" Type="{t}"/>' for f, t in fields.items())
            + '<NavigationProperty Name="KNS_Other" Type="Collection(M.KNS_Other)"/></EntityType>'
            for name, (key, fields, _) in self.tables.items())
        sets = "".join(f'<EntitySet Name="{name}" EntityType="M.{name}"/>' for name in self.tables)
        return (f'<edmx:Edmx Version="4.0" xmlns:edmx="{NS}edmx"><edmx:DataServices><Schema Namespace="M" xmlns="{NS}edm">{kinds}</Schema>'
                f'<Schema Namespace="D" xmlns="{NS}edm"><EntityContainer Name="C">{sets}</EntityContainer></Schema></edmx:DataServices></edmx:Edmx>')

    def __call__(self, request):
        assert request.method == "GET"
        name, query = request.url.path.rsplit("/", 1)[1], request.url.params
        self.asked.append((name, query.get("$filter")))
        assert " or " not in query.get("$filter", ""), "the feed refused such a question once"
        if answer := self.wrong.pop(len(self.asked), None):
            if isinstance(answer, BaseException):
                raise answer
            return answer
        if name == "$metadata":
            return httpx.Response(200, text=self.description())
        key, fields, rows = self.tables[name]
        if rows is None:
            return httpx.Response(404)
        order = query["$orderby"].split(",")
        assert [one.removesuffix(" desc") for one in order] == [*key]
        found = sorted((row for row in rows if self.fits(row, query.get("$filter"))), key=lambda row: [row[k] for k in key], reverse="desc" in order[0])
        chosen = self.chosen[name] = query["$select"].split(",") if "$select" in query else None
        # With escapes, so half a character can be sent too.
        return httpx.Response(200, text=json.dumps({"@odata.count": len(found), "value": [
            {f: row[f] for f in chosen or row} for row in found[:min(int(query["$top"]), 100)]]}))

    @staticmethod
    def fits(row, asked):
        if not asked:
            return True
        words = re.findall(r"'(?:[^']|'')*'|[()]|[^\s()]+", asked)
        ours, at = "", 0
        while at < len(words):
            if words[at] in ("(", ")", "and", "or"):
                ours += f" {words[at]} "
                at += 1
                continue
            field, how, value = words[at:at + 3]
            value = value[1:-1].replace("''", "'") if value[0] == "'" else int(value) if re.fullmatch(r"-?\d+", value) else value
            mine = row[field]
            if field == "LastUpdatedDate":
                mine, value = (datetime.fromisoformat(v) for v in (mine, value))
            ours += str({"eq": mine == value, "gt": mine > value, "ge": mine >= value}[how])
            at += 3
        return eval(ours)  # noqa: S307 - only True, False, and, or and brackets


@pytest.fixture
def feed():
    return StandIn()


@pytest.fixture
async def address():
    if not SERVER:
        pytest.skip("GOLDEN_TEST_POSTGRES is not set")
    name = f"archive_test_{secrets.token_hex(4)}"
    server = await asyncpg.connect(f"{SERVER}/postgres")
    await server.execute(f"CREATE DATABASE {name}")
    yield f"{SERVER}/{name}"
    await server.execute(f"DROP DATABASE {name} WITH (FORCE)")
    await server.close()


@pytest.fixture
def do(feed, address, capsys):
    """Runs a command as a person would. Returns its code and all that it said."""
    met = set()

    async def run(*command, left_out=None, never=frozenset(), may_read=None, known=None, **more):
        waits = []
        met.update(feed.tables)
        may_read = met - never if may_read is None else may_read

        async def wait(seconds):
            waits.append(seconds)
        run.waits = waits
        client = httpx.AsyncClient(transport=httpx.MockTransport(feed))
        code = await archive.run(archive.arguments(["--to", address, *map(str, command)]), client, left_out or {}, never, frozenset(may_read), known or {}, wait=wait, **{"busy": lambda: False} | more)
        said = capsys.readouterr()
        return code, said.out + said.err
    return run


@pytest.fixture
async def sql(address):
    """Asks the archive's database, between commands."""
    async def ask(query, *args):
        db = await asyncpg.connect(address)
        try:
            return [tuple(row) for row in await db.fetch(query, *args)]
        finally:
            await db.close()
    return ask
