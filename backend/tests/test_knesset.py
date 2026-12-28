import httpx
import pytest
from sqlalchemy import select

from app.knesset import DOCUMENTS, ISRAEL, IncompleteFeed, feed_day, fetch_passed_bills, import_laws, published_at, read_list, write_laws
from app.models import Decision

PAGE = 100


def feed(documents: int, bills: int = 1, hidden: int = 0) -> httpx.AsyncClient:
    """A stand-in for the Knesset feed: at most 100 rows per list, nested or not,
    and a 404 for the link it gives to the rest of a nested list.
    `hidden` documents are counted but never returned."""
    docs = [{"Id": i, "GroupTypeDesc": "חומר רקע", "ApplicationDesc": "PDF", "FilePath": f"https://feed.test/{i}.pdf"}
            for i in range(documents)]
    laws = [{"Id": n, "KnessetNum": 25, "Name": f"חוק {n}", DOCUMENTS: docs[:PAGE],
             f"{DOCUMENTS}@odata.count": documents + hidden,
             f"{DOCUMENTS}@odata.nextLink": f"https://feed.test/KNS_Bill/{n}/{DOCUMENTS}?$skip={PAGE}"}
            for n in range(1, bills + 1)]

    def answer(request: httpx.Request) -> httpx.Response:
        path, query = request.url.path, request.url.params
        if path.endswith("/KNS_Bill"):
            rows, count = laws, bills
        elif path.endswith(f"/{DOCUMENTS}") and query.get("$filter", "").startswith("BillID eq "):
            rows, count = docs, documents + hidden
        else:
            return httpx.Response(404)
        skip = int(query.get("$skip", 0))
        body = {"value": rows[skip:skip + PAGE], "@odata.count": count}
        if skip + PAGE < len(rows):
            body["@odata.nextLink"] = str(request.url.copy_set_param("$skip", skip + PAGE))
        return httpx.Response(200, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


async def test_reads_every_law_and_every_document(db):
    async with feed(documents=234, bills=101) as client:
        bills = [b async for b in fetch_passed_bills(client, "x")]
    assert len(bills) == 101
    assert all(len(b[DOCUMENTS]) == 234 for b in bills)

    await write_laws(db, bills[:1])
    await db.commit()
    law = await db.get(Decision, 1)
    assert len({d["url"] for d in law.documents}) == 234


async def test_an_incomplete_list_stops_the_import():
    async with feed(documents=134, hidden=1) as client:
        with pytest.raises(IncompleteFeed):
            [b async for b in fetch_passed_bills(client, "x")]


def failing(times: int, failure) -> tuple[httpx.AsyncClient, list]:
    """A feed whose first requests fail: with a status code, or by raising."""
    asked = []

    def answer(request):
        asked.append(request)
        if len(asked) > times:
            return httpx.Response(200, json={"value": [{"Id": 1}], "@odata.count": 1})
        if isinstance(failure, int):
            return httpx.Response(failure)
        raise failure

    return httpx.AsyncClient(transport=httpx.MockTransport(answer)), asked


@pytest.fixture
def pauses(monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr("app.knesset.asyncio.sleep", sleep)
    return waited


@pytest.mark.parametrize("failure", [500, 503, httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("dropped")])
async def test_the_feed_fails_once_then_works(pauses, failure):
    client, asked = failing(1, failure)
    assert await read_list(client, "KNS_Bill", filter="x") == [{"Id": 1}]
    assert len(asked) == 2 and asked[0].url == asked[1].url


@pytest.mark.parametrize("failure,error", [(500, httpx.HTTPStatusError), (httpx.ConnectError("no"), httpx.ConnectError)])
async def test_the_feed_keeps_failing(db, pauses, failure, error):
    client, asked = failing(99, failure)
    with pytest.raises(error):
        await import_laws(db, client)
    assert len(asked) == 5 and pauses == [5, 10, 20, 40]
    assert (await db.scalars(select(Decision))).all() == []


async def test_a_small_list_waits_less(pauses):
    client, asked = failing(99, 500)
    with pytest.raises(httpx.HTTPStatusError):
        await read_list(client, "KNS_PlenumVoteResult")
    assert len(asked) == 3 and pauses == [2, 4]


async def test_a_refused_request_is_not_repeated(pauses):
    client, asked = failing(99, 404)
    with pytest.raises(httpx.HTTPStatusError):
        await read_list(client, "KNS_Bill")
    assert len(asked) == 1


@pytest.mark.parametrize("written, day, clock", [
    ("2000-04-07T00:00:00+03:00", "2000-04-07", "00:00"),  # Israel was still at +02:00 on that day
    ("2023-07-04T00:00:00+03:00", "2023-07-04", "00:00"),  # a correct summer offset
    ("2024-01-02T00:00:00+02:00", "2024-01-02", "00:00"),
    ("1991-03-27T23:00:00+02:00", "1991-03-28", "00:00"),  # midnight in Israel, at +03:00
    ("2026-04-29T19:20:00+03:00", "2026-04-29", "19:20"),
])
def test_a_law_keeps_the_day_the_feed_says(written, day, clock):
    assert published_at(written).utcoffset().total_seconds() == 0
    assert published_at(written).astimezone(ISRAEL).strftime("%Y-%m-%d %H:%M") == f"{day} {clock}"


@pytest.mark.parametrize("written, day", [
    ("2024-01-02T00:00:00+02:00", "2024-01-02"),  # winter
    ("2023-07-04T00:00:00+03:00", "2023-07-04"),  # summer
    ("1993-09-14T00:00:00+03:00", "1993-09-14"),  # summer by today's rules, but Israel had already gone back
    ("1948-05-14T00:00:00+03:00", "1948-05-14"),  # its first summer time began nine days later
    ("1948-06-01T00:00:00+03:00", "1948-06-01"),  # and was at +04:00
    ("2025-07-20T10:04:00+03:00", "2025-07-20"),  # a real hour
    ("2024-01-01T22:30:00+00:00", "2024-01-02"),  # a real hour, written in another offset
])
def test_a_date_in_the_feed_is_the_day_that_is_written(written, day):
    assert str(feed_day(written)) == day
