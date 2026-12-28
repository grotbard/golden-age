"""The import and API on real rows of the Knesset's feed (tests/data/votes_feed.json):
every member of the 25th Knesset, and six votes."""

import copy
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import event, func, select

from app import votes
from app.models import Decision, DecisionSource, FinalVote, Person, VoteRecord
from app.votes import Period, UnexpectedVotes, check_factions, import_votes, merge

FEED = json.loads((Path(__file__).parent / "data/votes_feed.json").read_text())
LISTS = {"KNS_Position": "positions", "KNS_PersonToPosition": "people",
         "KNS_PlenumVote": "votes", "KNS_PlenumVoteResult": "results"}
BUDGET, CLOSE, SINGLE, SWITCH, REPLACED, HANDS = 2203820, 2223566, 2211578, 2215131, 2199304, 2190785
NO_VOTE = 1


def serve(feed) -> httpx.AsyncClient:
    """The feed's lists, in pages of 100."""
    def answer(request):
        query = request.url.params
        rows = feed[LISTS[request.url.path.rsplit("/", 1)[1]]]
        if vote := re.fullmatch(r"VoteID eq (\d+)", query["$filter"] if "$filter" in query else ""):
            rows = [r for r in rows if r["VoteID"] == int(vote[1])]
        skip = int(query.get("$skip", 0))
        body = {"value": rows[skip:skip + 100], "@odata.count": len(rows)}
        if skip + 100 < len(rows):
            body["@odata.nextLink"] = str(request.url.copy_set_param("$skip", skip + 100))
        return httpx.Response(200, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


@pytest.fixture
def feed():
    return copy.deepcopy(FEED)


@pytest.fixture
async def laws(db):
    for bill in (BUDGET, CLOSE, SINGLE, SWITCH, REPLACED, HANDS, NO_VOTE):
        db.add(Decision(source=DecisionSource.knesset_law, external_id=str(bill), title=f"חוק {bill}",
                        term=25, source_url="x", documents=[], tags=[]))
    await db.commit()
    return {int(d.external_id): d.id for d in await db.scalars(select(Decision))}


async def run(db, feed):
    async with serve(feed) as client:
        return await import_votes(db, client)


async def vote_on(client, id_):
    return (await client.get(f"/api/laws/{id_}/vote")).json()


async def test_reference_votes(client, db, laws, feed):
    counts = await run(db, feed)
    assert counts == {"laws": 7, "final votes": 6, "recorded by name": 5, "10 or fewer recorded": 2, "members": 152}

    expected = {BUDGET: (64, 56, 0, 0, 120), CLOSE: (59, 58, 0, 1, 118), SINGLE: (1, 0, 0, 0, 1)}
    for bill, numbers in expected.items():
        totals = (await vote_on(client, laws[bill]))["vote"]["totals"]
        assert tuple(totals[k] for k in ("for", "against", "abstained", "present", "recorded")) == numbers


async def test_totals_equal_the_lists_behind_them(client, db, laws, feed):
    await run(db, feed)
    for bill in (BUDGET, CLOSE, SINGLE, SWITCH, REPLACED):
        vote = (await vote_on(client, laws[bill]))["vote"]
        members = [m for f in vote["factions"] for m in f["members"]]
        assert len(members) == len({m["id"] for m in members})
        results = Counter(m["result"] for m in members if m["result"])
        assert {k: v for k, v in vote["totals"].items() if v and k != "recorded"} == dict(results)
        assert vote["totals"]["recorded"] == results.total()
        # Everyone who served that day appears once: 120 seats.
        assert len(members) + len(vote["replaced"]) - (120 if not vote["replaced"] else 121) == 0


async def test_a_member_page_matches_the_law_pages(client, db, laws, feed):
    await run(db, feed)
    votes = {id_: (await vote_on(client, id_))["vote"] for bill, id_ in laws.items() if bill not in (HANDS, NO_VOTE)}
    people = (await client.get("/api/legislators")).json()
    assert len(people) == 152
    assert [(p["last_name"], p["first_name"]) for p in people] == sorted((p["last_name"], p["first_name"]) for p in people)
    for person in people:
        page = (await client.get(f"/api/legislators/{person['id']}")).json()
        from_laws = {id_: m["result"] for id_, v in votes.items() for f in v["factions"]
                     for m in f["members"] if m["id"] == person["id"]}
        assert {v["law_id"]: v["result"] for v in page["votes"]} == from_laws
        assert {v["law_id"] for v in page["replaced"]} == {
            id_ for id_, v in votes.items() if person["id"] in {r["id"] for r in v["replaced"]}}
        assert page["totals"]["recorded"] == sum(r is not None for r in from_laws.values())
        assert [v["date"] for v in page["votes"]] == sorted((v["date"] for v in page["votes"]), reverse=True)


async def test_members_replaced_that_day_are_listed_apart(client, db, laws, feed):
    await run(db, feed)
    vote = (await vote_on(client, laws[REPLACED]))["vote"]
    assert vote["date"] == "2023-02-07"
    assert {r["id"] for r in vote["replaced"]} == {30055, 30874}  # one left, one joined

    # Recorded after all: then the vote counts.
    row = next(r for r in feed["results"] if r["VoteID"] == 38089)
    feed["results"].append(row | {"Id": 1, "MkId": 30874})
    await run(db, feed)
    vote = (await vote_on(client, laws[REPLACED]))["vote"]
    assert {r["id"] for r in vote["replaced"]} == {30055}
    assert vote["totals"]["recorded"] == 10


async def test_a_member_who_left_and_returned_counts_only_while_serving(client, db, laws, feed):
    await run(db, feed)
    page = (await client.get("/api/legislators/30857")).json()
    assert [p["start"] for p in page["service"]] == ["2022-11-15", "2025-01-21"]
    assert page["votes"] == []  # every vote here falls between the two periods


async def test_changing_faction_on_the_day_of_the_vote(client, db, laws, feed):
    await run(db, feed)
    factions = (await vote_on(client, laws[SWITCH]))["vote"]["factions"]
    changed = {(m["id"], f["id"]) for f in factions for m in f["members"] if m["left_faction"]}
    assert changed == {(4397, 1108), (30118, 1108), (30082, 1108), (1027, 1108)}
    assert {m["left_faction"] for f in factions for m in f["members"]} == {None, "המחנה הממלכתי"}


async def test_no_names_no_vote_and_never_checked_are_three_things(client, db, laws, feed):
    assert await vote_on(client, laws[NO_VOTE]) == {"checked_at": None, "vote": None}
    await run(db, feed)
    missing = await vote_on(client, laws[NO_VOTE])
    assert missing["checked_at"] and missing["vote"] is None
    hands = (await vote_on(client, laws[HANDS]))["vote"]
    assert hands["method"] == "show_of_hands" and hands["totals"] is None and hands["factions"] == []
    assert (await client.get("/api/laws/999/vote")).status_code == 404
    assert (await client.get("/api/legislators/999")).status_code == 404


async def test_rerunning_changes_nothing(db, laws, feed):
    async def rows():
        return [await db.scalar(select(func.count()).select_from(t)) for t in (Person, FinalVote, VoteRecord)]
    await run(db, feed)
    first = await rows()
    await run(db, feed)
    assert await rows() == first == [152, 6, 366]


async def test_members_are_updated_in_place_and_only_those_gone_are_removed(db, laws, feed):
    await run(db, feed)
    stays, gone = 30857, 30055
    deleted = []

    @event.listens_for(db.bind.sync_engine, "before_cursor_execute")
    def _(conn, cursor, statement, parameters, *rest):
        if statement.startswith(("DELETE FROM people", "INSERT INTO people")):
            deleted.append((statement.split()[0], len(parameters)))

    feed["people"] = [p for p in feed["people"] if p["PersonID"] != gone]
    feed["results"] = [r for r in feed["results"] if r["MkId"] != gone]
    for row in feed["people"]:
        if row["PersonID"] == stays:
            row["KNS_Person"] = row["KNS_Person"] | {"LastName": "שם חדש"}
    await run(db, feed)
    assert [kind for kind, _ in deleted] == ["DELETE"]  # nobody is written again
    db.expire_all()
    assert (await db.get(Person, stays)).last_name == "שם חדש"
    assert await db.get(Person, gone) is None
    assert await db.scalar(select(func.count()).select_from(Person)) == 151


def _second_final_vote(feed):
    feed["votes"].append(feed["votes"][0] | {"Id": 1})


def _unknown_result(feed):
    feed["results"][0]["ResultCode"] = 5


def _twice(feed):
    feed["results"].append(feed["results"][0] | {"Id": 1})


def _over_120(feed):
    recorded = {r["MkId"] for r in feed["results"] if r["VoteID"] == 39240}
    other = next(p["PersonID"] for p in feed["people"] if p["PersonID"] not in recorded)
    feed["results"].append({"Id": 1, "MkId": other, "VoteID": 39240, "ResultCode": 7, "ResultDesc": "בעד"})


def _not_a_member(feed):
    feed["results"][0]["MkId"] = 30874 if feed["results"][0]["VoteID"] != 38089 else 1


def _missing_names(feed):
    feed["results"] = [r for r in feed["results"] if r["VoteID"] != 39240]


def _position_renamed(feed):
    feed["positions"][0]["Description"] = "ח״כ"


@pytest.mark.parametrize("spoil,message", [
    (_second_final_vote, "more than one final vote"), (_unknown_result, "unknown result"),
    (_twice, "appears twice"), (_over_120, "121 members"), (_not_a_member, "was not a member"),
    (_missing_names, "0 members recorded"), (_position_renamed, "positions missing"),
])
async def test_anything_unexpected_stops_the_import_and_changes_nothing(db, laws, feed, spoil, message):
    await run(db, feed)
    spoil(feed)
    with pytest.raises(UnexpectedVotes, match=message):
        await run(db, feed)
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(VoteRecord)) == 366


def test_periods_of_one_faction_are_merged_and_a_new_name_is_not_a_switch():
    d = date
    merged = merge([
        Period(d(2023, 3, 1), d(2023, 5, 1), 7, "שם חדש"), Period(d(2023, 1, 1), d(2023, 3, 1), 7, "שם ישן"),
        Period(d(2023, 2, 1), d(2023, 2, 5), 7, "שם ישן"), Period(d(2024, 1, 1), d(2024, 2, 1), 7, "שם חדש"),
    ])
    assert [(p.start, p.end, p.faction_name) for p in merged] == [
        (d(2023, 1, 1), d(2023, 5, 1), "שם חדש"), (d(2024, 1, 1), d(2024, 2, 1), "שם חדש")]


def test_only_a_real_overlap_between_two_factions_fails():
    a = Period(date(2023, 1, 1), date(2023, 3, 1), 7, "א")
    check_factions(1, [a, Period(date(2023, 3, 1), date(2023, 5, 1), 8, "ב")])
    with pytest.raises(UnexpectedVotes, match="two factions at once"):
        check_factions(1, [a, Period(date(2023, 2, 28), date(2023, 5, 1), 8, "ב")])


def test_a_vote_after_midnight_belongs_to_the_israeli_day():
    from app.votes import israeli_day
    assert israeli_day(datetime(2023, 2, 13, 23, 5, tzinfo=timezone.utc)) == date(2023, 2, 14)
    # Midnight in UTC is a moment like any other: in summer it is already three at night, and in a
    # summer-time offset that Israel didn't use it is still the day before.
    assert israeli_day(datetime(2023, 7, 4, 0, 0, tzinfo=timezone.utc)) == date(2023, 7, 4)
    assert israeli_day("1993-09-14T00:00:00+03:00") == date(1993, 9, 13)


async def test_service_and_factions_keep_the_days_the_feed_says(monkeypatch):
    """Midnight with a summer-time offset that Israel didn't use on that day."""
    period = {"PersonID": 1, "KNS_Person": {"FirstName": "דנה", "LastName": "כהן"}, "KnessetNum": 13, "FactionID": 7,
              "FactionName": "א", "StartDate": "1993-09-14T00:00:00+03:00", "FinishDate": "1995-09-20T00:00:00+03:00"}
    feed = {
        "KNS_Position": [{"Id": 43, "Description": "חבר הכנסת"}, {"Id": 61, "Description": "חברת הכנסת"}, {"Id": 54, "Description": "חבר/ת סיעה"}],
        "KNS_PersonToPosition": [period | {"PositionID": 43}, period | {"PositionID": 54}],
    }

    async def read_list(client, name, **query):
        return feed[name]
    monkeypatch.setattr(votes, "read_list", read_list)
    member, = await votes._read_members(None, [13])
    assert [(str(p.start_date), str(p.end_date)) for p in (*member.service, *member.factions)] == [("1993-09-14", "1995-09-20")] * 2
