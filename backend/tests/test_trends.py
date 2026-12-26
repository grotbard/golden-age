from datetime import date, datetime, timezone

import httpx
import pytest

from app.models import Decision, DecisionSource, FinalVote, KnessetSession, VoteMethod
from app.sessions import UnexpectedSessions, import_sessions
from sqlalchemy import select

UTC = timezone.utc
CHECKED = datetime(2024, 1, 10, 12, tzinfo=UTC)
VOTES = [
    datetime(2023, 5, 31, 20, 59, tzinfo=UTC),  # 23:59 in Israel, still May
    datetime(2023, 5, 31, 21, 0, tzinfo=UTC),  # 00:00 on 1 June in Israel
    datetime(2023, 6, 20, 9, tzinfo=UTC),
    datetime(2023, 8, 15, 9, tzinfo=UTC),  # during the recess
    datetime(2024, 1, 3, 9, tzinfo=UTC),
]


@pytest.fixture
async def data(db):
    for number, vote in enumerate([*VOTES, None]):
        law = Decision(source=DecisionSource.knesset_law, external_id=str(number), title=f"חוק {number}", term=25,
                       source_url="x", documents=[], tags=[], vote_checked_at=CHECKED,
                       # Published much later, which must not matter.
                       published_at=datetime(2023, 12, 1, tzinfo=UTC))
        if vote:
            law.final_vote = FinalVote(external_id=number, voted_at=vote, method=VoteMethod.electronic)
        db.add(law)
    db.add(Decision(source=DecisionSource.knesset_law, external_id="new", title="עוד לא נבדק", term=25,
                    source_url="x", documents=[], tags=[]))
    db.add_all([
        KnessetSession(term=25, number=1, start_date=date(2023, 5, 7), end_date=date(2023, 7, 30)),
        KnessetSession(term=25, number=2, start_date=date(2023, 10, 15), end_date=None),
    ])
    await db.commit()


async def test_every_number_equals_its_list(client, data):
    out = (await client.get("/api/trends")).json()
    known = {law["id"] for law in (await client.get("/api/laws")).json()}
    assert out["charts"]
    for chart in out["charts"]:
        for measure in [*chart["bars"], chart["left_out"]]:
            assert measure["count"] == len(measure["laws"]) == len(set(measure["laws"])), measure["key"]
            assert set(measure["laws"]) <= known
        # Each checked law is behind exactly one number.
        laws = [law for m in [*chart["bars"], chart["left_out"]] for law in m["laws"]]
        assert len(laws) == len(set(laws)) == len(VOTES) + 1
        assert len({m["key"] for m in [*chart["bars"], chart["left_out"]]}) == len(chart["bars"]) + 1


async def test_pace_goes_by_the_israeli_month_of_the_vote(client, data):
    out = (await client.get("/api/trends")).json()
    [chart] = out["charts"]
    bars = {b["key"]: b for b in chart["bars"]}
    assert {k: b["count"] for k, b in bars.items()} == {
        "2023-05": 1, "2023-06": 2, "2023-07": 0, "2023-08": 1, "2023-09": 0,
        "2023-10": 0, "2023-11": 0, "2023-12": 0, "2024-01": 1,
    }
    assert {k: b["recess"] for k, b in bars.items() if b["recess"]} == {
        "2023-07": "part", "2023-08": "whole", "2023-09": "whole", "2023-10": "part",
    }
    assert chart["recesses"] == [{"start": "2023-07-31", "end": "2023-10-14"}]
    assert [k for k, b in bars.items() if b["partial"]] == ["2024-01"]
    assert {b["term"] for b in bars.values()} == {25}
    assert out["as_of"] == "2024-01-10"
    assert out["voted_on"]["2"] == "2023-06-01"
    assert chart["title"] == "החודש העמוס ביותר: 2 חוקים ביוני 2023"
    assert chart["left_out"]["count"] == 1  # the law never looked up is not in it


async def test_a_recess_still_running_ends_on_the_day_of_the_data(client, data, db):
    last = await db.scalar(select(KnessetSession).where(KnessetSession.number == 2))
    last.end_date = date(2023, 12, 20)
    await db.commit()
    [chart] = (await client.get("/api/trends")).json()["charts"]
    assert chart["recesses"][-1] == {"start": "2023-12-21", "end": "2024-01-10"}
    assert chart["bars"][-1]["recess"] == "whole"


async def test_no_charts_before_the_imports(client, db):
    assert (await client.get("/api/trends")).json() == {"as_of": None, "voted_on": {}, "charts": []}


def row(id_, number, start, end, assembly=1, term=25):
    return {"Id": id_, "KnessetNum": term, "Plenum": number, "Assembly": assembly,
            "PlenumStart": f"{start}T00:00:00+03:00", "PlenumFinish": end and f"{end}T00:00:00+03:00"}


def serve(rows):
    return httpx.AsyncClient(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={"value": rows, "@odata.count": len(rows)})))


FIRST = [row(1, 1, "2023-05-07", "2023-07-30"), row(2, 1, "2023-05-07", "2023-07-30", assembly=2)]


async def test_imports_each_session_once_and_again(db, data):
    for _ in range(2):
        async with serve([*FIRST, row(3, 2, "2023-10-15", None)]) as feed:
            assert await import_sessions(db, feed) == 2
    stored = (await db.scalars(select(KnessetSession).order_by(KnessetSession.start_date))).all()
    assert [(s.number, s.start_date, s.end_date) for s in stored] == [
        (1, date(2023, 5, 7), date(2023, 7, 30)), (2, date(2023, 10, 15), None)]


@pytest.mark.parametrize("rows,message", [
    ([*FIRST, row(3, 1, "2023-05-08", "2023-07-30")], "two sets of dates"),
    ([*FIRST, row(3, 2, "2023-07-30", None)], "not over"),
    ([row(1, 1, "2023-05-07", None), row(2, 2, "2023-10-15", None)], "not over"),
    ([row(1, 1, "2023-05-07", "2023-05-01")], "ends before"),
    ([row(1, 1, "2023-05-07", None, term=24)], "no sessions for Knesset"),
])
async def test_a_contradiction_stops_the_import_and_changes_nothing(db, data, rows, message):
    async with serve(rows) as feed:
        with pytest.raises(UnexpectedSessions, match=message):
            await import_sessions(db, feed)
    assert len((await db.scalars(select(KnessetSession))).all()) == 2
