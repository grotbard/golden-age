import httpx
import pytest

from app.knesset import DOCUMENTS, IncompleteFeed, fetch_passed_bills, upsert_bill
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
        bills = [b async for b in fetch_passed_bills(client, 25)]
    assert len(bills) == 101
    assert all(len(b[DOCUMENTS]) == 234 for b in bills)

    await upsert_bill(db, bills[0])
    await db.commit()
    law = await db.get(Decision, 1)
    assert len({d["url"] for d in law.documents}) == 234


async def test_an_incomplete_list_stops_the_import():
    async with feed(documents=134, hidden=1) as client:
        with pytest.raises(IncompleteFeed):
            [b async for b in fetch_passed_bills(client, 25)]
