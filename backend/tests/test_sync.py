"""The daily sync against a small feed that can fail, change and lose laws."""
import asyncio
import re
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import delete, func, select, update

from app import explanations, knesset, open_questions, our_topics, repeals, rulings, sync, validity, votes
from app.configuration import settings
from app.known_validity import KnownValidity
from app.main import app, lifespan
from app.models import (
    BillCounts, Citizen, CitizenAnswers, Decision, DecisionAnalysis, EarlierFaction, EarlierService, FactionMembership, FinalVote, KnessetSession,
    Ministry, Person, Repeal, Role, RoleRead, Scope, ServicePeriod, SyncOutcome, SyncRun, Validity, VoteRecord, VoteResult,
)
from app.repeals import KnownRepeal
from app.sync import failing, next_run_at, run_roles, run_sync
from app.votes import FINAL_VOTE, ROUND_DAYS, StoredVote, must_read
from scripts.sync import import_roles, lines, role_lines

UTC = timezone.utc
LAWS = 120  # so that one law is under 1%


class Feed:
    def __init__(self) -> None:
        self.bills = {n: self.bill(n, f"חוק {n}") for n in range(1, LAWS + 1)}
        self.votes = {7: self.vote(7, 1), 8: self.vote(8, 2)}
        self.results = {7: {1: 7}, 8: {1: 8}}
        # {list: the error status it answers with}
        self.down: dict[str, int] = {}
        self.asked: list[str] = []
        # What was asked for beside the rows themselves.
        self.expanded: set[str] = set()
        self.older_roles: list[dict] = []
        self.roles = [self.role(10, 57, DutyDesc="שרת האוצר", GovMinistryID=5, GovMinistryName="משרד האוצר", GovernmentNum=37)]

    @staticmethod
    def role(id_, position, **more):
        return {"Id": id_, "PersonID": 1, "PositionID": position, "KnessetNum": 25, "StartDate": "2022-12-29T00:00:00+02:00",
                "FinishDate": None, "GovMinistryID": None, "GovMinistryName": None, "DutyDesc": None, "FactionID": None,
                "GovernmentNum": None, "CommitteeID": None, "CommitteeName": None,
                "KNS_Person": {"FirstName": "דנה", "LastName": "כהן"}} | more

    @staticmethod
    def bill(id_, name, summary="תקציר", term=25):
        return {"Id": id_, "KnessetNum": term, "Name": name, "SummaryLaw": summary, "SubTypeDesc": "ממשלתית",
                "PublicationDate": "2024-01-02T00:00:00+02:00", knesset.DOCUMENTS: [], f"{knesset.DOCUMENTS}@odata.count": 0}

    @staticmethod
    def vote(id_, bill, updated="2024-01-01T12:00:00+02:00"):
        return {"Id": id_, "ItemID": bill, "ForOptionDesc": FINAL_VOTE, "VoteMethodID": 1, "VoteMethodDesc": "אלקטרונית",
                "VoteDateTime": "2024-01-01T12:00:00+02:00", "LastUpdatedDate": updated}

    def passed(self, filter_):
        if which := re.search(r"KnessetNum (ge|eq) (\d+)", filter_):
            how, term = which[1], int(which[2])
            return [b for b in self.bills.values() if (b["KnessetNum"] >= term if how == "ge" else b["KnessetNum"] == term)]
        ids = {int(n) for n in re.findall(r"Id eq (\d+)", filter_)}
        return [b for b in self.bills.values() if b["Id"] in ids]

    def rows(self, name, filter_):
        period = {"PersonID": 1, "KNS_Person": {"FirstName": "דנה", "LastName": "כהן"}, "StartDate": "2022-11-15T00:00:00+02:00",
                  "FinishDate": None, "KnessetNum": 25, "FactionID": 1, "FactionName": "סיעה"}
        return {
            "KNS_Bill": [{"Id": 900, "SubTypeDesc": "פרטית"}] if "SubTypeID" in filter_ else self.passed(filter_),
            "KNS_Position": [{"Id": 43, "Description": "חבר הכנסת"}, {"Id": 61, "Description": "חברת הכנסת"},
                             {"Id": 54, "Description": "חבר/ת סיעה"}],
            "KNS_PersonToPosition": [
                period | {"Id": 1, "PositionID": 43}, period | {"Id": 2, "PositionID": 54},
                *([] if "PositionID" in filter_ else self.roles)] if "KnessetNum lt 25" not in filter_ else self.older_roles,
            "KNS_Committee": [{"Id": 1, "Name": "ועדת הכספים", "KnessetNum": 25, "CommitteeTypeDesc": "ועדה ראשית", "ParentCommitteeID": None}],
            "KNS_PlenumVote": list(self.votes.values()),
            "KNS_PlenumVoteResult": [
                {"Id": i, "MkId": member, "ResultCode": code, "ResultDesc": ""}
                for i, (member, code) in enumerate(self.results.get(int(filter_.split()[-1]), {}).items())
            ] if name == "KNS_PlenumVoteResult" else [],
            "KNS_KnessetDates": [{"Id": t, "KnessetNum": t, "Plenum": 1, "PlenumStart": f"{1997 + t}-11-15T00:00:00+02:00",
                                  "PlenumFinish": f"{1997 + t}-12-15T00:00:00+02:00"} for t in (25, 26)],
            "KNS_BillUnion": [], "KNS_IsraelLaw": [], "KNS_IsraelLawClassificiation": [], "KNS_LawBinding": [],
        }[name]

    def answer(self, request):
        name, query = request.url.path.rsplit("/", 1)[1], request.url.params
        self.asked.append(f"{name} {query.get('$filter', '')}")
        self.expanded |= {query['$expand']} if name == "KNS_PersonToPosition" else set()
        for down, status in self.down.items():
            if down in (name, query.get("$filter", "").rpartition("(")[2].strip(")")):
                return httpx.Response(status)
        rows, skip = self.rows(name, query.get("$filter", "")), int(query.get("$skip", 0))
        body = {"value": rows[skip:skip + 100], "@odata.count": len(rows)}
        if skip + 100 < len(rows):
            body["@odata.nextLink"] = str(request.url.copy_set_param("$skip", skip + 100))
        return httpx.Response(200, json=body)

    async def sync(self) -> SyncRun:
        self.asked.clear()
        return await run_sync(httpx.AsyncClient(transport=httpx.MockTransport(self.answer)))


@pytest.fixture
def lists(monkeypatch):
    """Our hand-checked lists, empty unless a test fills them."""
    def fill(known_repeals=(), known_validity=()):
        monkeypatch.setattr(repeals, "KNOWN_REPEALS", known_repeals)
        monkeypatch.setattr(validity, "KNOWN_VALIDITY", known_validity)
        monkeypatch.setattr(validity, "KNOWN_OUTCOMES", ())
        monkeypatch.setattr(rulings, "KNOWN_RULINGS", ())
        monkeypatch.setattr(our_topics, "WOMEN", ())
        monkeypatch.setattr(explanations, "OLD_LAWS", ())
    fill()
    return fill


@pytest.fixture
async def feed(db, lists, monkeypatch):
    async def at_once(_):
        pass
    monkeypatch.setattr(knesset.asyncio, "sleep", at_once)
    feed = Feed()
    first = await feed.sync()
    assert (first.outcome, first.new, first.feed_count, first.our_count) == (SyncOutcome.success, LAWS, LAWS, LAWS)
    return feed


async def law(db, bill) -> Decision:
    db.expire_all()
    return await db.scalar(select(Decision).where(Decision.external_id == str(bill)))


async def count(db, table) -> int:
    return await db.scalar(select(func.count()).select_from(table))


async def shown(client, bill, db) -> dict:
    return (await client.get(f"/api/laws/{(await law(db, bill)).id}")).json()


async def test_a_second_run_changes_nothing(feed, db):
    run = await feed.sync()
    assert (run.outcome, run.new, run.changed, run.missing) == (SyncOutcome.success, 0, 0, 0)
    assert not run.report["waiting"] and not run.report["new"], "laws that came with the first import are not news"
    assert (await count(db, FinalVote), await count(db, KnessetSession), await count(db, BillCounts)) == (2, 2, 1)
    assert LAWS - 2 == len(run.report["no_final_vote"])


async def test_a_new_law_waits_for_a_check_and_leaves_when_it_is_done(feed, db, client, lists):
    feed.bills[500] = feed.bill(500, "חוק חדש (הוראת שעה)", summary=None, term=26)
    run = await feed.sync()
    assert run.report["new"] == [{"bill": 500, "title": "חוק חדש (הוראת שעה)", "summary": False}]
    assert run.report["waiting"] == [{"bill": 500, "title": "חוק חדש (הוראת שעה)", "look": ["may be temporary"]}]
    assert (await shown(client, 500, db))["awaiting_check"] and not (await shown(client, 1, db))["awaiting_check"]

    # It stays in every report until both questions are answered.
    lists(known_validity=(KnownValidity(500, Scope.none, validity.fingerprint(None)),))
    run = await feed.sync()
    assert [w["bill"] for w in run.report["waiting"]] == [500] and not run.report["new"]
    repeals.REVIEWED_WITHOUT_REPEAL[500] = "nothing"
    try:
        run = await feed.sync()
    finally:
        del repeals.REVIEWED_WITHOUT_REPEAL[500]
    assert not run.report["waiting"] and not (await shown(client, 500, db))["awaiting_check"]


async def test_a_law_named_as_a_repeal_is_said_until_the_repeal_is_recorded(feed, db, client, lists):
    feed.bills[500] = feed.bill(500, "חוק 5 (ביטול), התשפ״ז–2026", term=26)
    run = await feed.sync()
    older = await shown(client, 5, db)
    assert older["maybe_repealed_by"]["title"].startswith("חוק 5 (ביטול)") and older["repeal"] is None
    assert run.report["waiting"][0]["look"] == ["is named as the repeal of 5"]
    lists(known_repeals=(KnownRepeal(5, 500, date(2024, 1, 2), "https://x"),))
    await feed.sync()
    older = await shown(client, 5, db)
    assert older["maybe_repealed_by"] is None and older["repeal"]


async def test_says_nothing_when_two_laws_have_that_name(feed, db, client):
    feed.bills[499] = feed.bill(499, "חוק 5")
    feed.bills[500] = feed.bill(500, "חוק 5 (ביטול)", term=26)
    run = await feed.sync()
    assert (await shown(client, 5, db))["maybe_repealed_by"] is None
    assert "5, 499, so nothing is shown on them" in str(run.report["waiting"])


async def test_a_changed_summary_removes_the_analysis_and_keeps_its_history(feed, db, client):
    for bill in (1, 2):
        analysed = await law(db, bill)
        analysed.analyzed_at, analysed.plain_summary = datetime.now(UTC), "בקיצור"
        db.add(DecisionAnalysis(decision_id=analysed.id, analyzed_at=datetime.now(UTC), model="m", version=1,
                                source_summary="תקציר", plain_summary="בקיצור", tags=[]))
        await db.commit()
    feed.bills[1]["SummaryLaw"] = "תקציר אחר"
    feed.bills[3]["Name"] = "שם אחר"
    run = await feed.sync()
    assert run.report["changed"] == [
        {"bill": 1, "title": "חוק 1", "fields": ["official_summary"], "analysis_removed": True},
        {"bill": 3, "title": "שם אחר", "fields": ["title"], "analysis_removed": False},
    ]
    assert [(await shown(client, b, db))["analysis_removed"] for b in (1, 2, 3)] == [True, False, False]
    assert (await law(db, 2)).plain_summary and await count(db, DecisionAnalysis) == 2


async def test_a_missing_law_stays_and_can_return(feed, db, client):
    gone = feed.bills.pop(1)
    run = await feed.sync()
    assert (run.report["missing"], run.our_count) == ([1], LAWS - 1)
    assert (await shown(client, 1, db))["missing"] and await count(db, FinalVote) == 2
    assert (await feed.sync()).report["missing"] == [], "it is news only once"
    feed.bills[1] = gone
    assert (await feed.sync()).report["returned"] == [1]
    assert not (await shown(client, 1, db))["missing"]


async def test_too_many_missing_laws_change_nothing(feed, db):
    del feed.bills[1], feed.bills[2]
    feed.bills[500] = feed.bill(500, "חדש")
    run = await feed.sync()
    assert run.outcome is SyncOutcome.failed and "2 of our 120" in run.failed["laws"] and run.laws_checked_at is None
    assert await count(db, Decision) == LAWS and (await law(db, 1)).missing_since is None


async def test_nothing_personal_is_ever_deleted(feed, db):
    citizen = Citizen(email="a@example.com", google_sub="g")
    db.add(citizen)
    await db.flush()
    db.add(CitizenAnswers(citizen_id=citizen.id, sealed="x", revision=uuid.uuid4(), updated_at=datetime.now(UTC)))
    await db.commit()
    feed.bills.pop(1)
    await feed.sync()
    assert (await count(db, Decision), await count(db, Citizen), await count(db, CitizenAnswers)) == (LAWS, 1, 1)


@pytest.mark.parametrize("name,step", [
    ("KNS_Bill", "laws"), ("KNS_PersonToPosition", "votes"), ("KNS_PlenumVoteResult", "votes"),
    ("KNS_KnessetDates", "sessions"), ("KNS_BillUnion", "counts"), ("KNS_Committee", "roles"),
])
async def test_a_step_that_cant_be_read_leaves_what_was_there(feed, db, client, monkeypatch, name, step):
    # Only the new vote is read. Which old ones have their turn depends on the day.
    monkeypatch.setattr("app.votes.must_read", lambda _, stored, __: stored is None)
    feed.down[name] = 500
    # The roles are read from the same list as the members.
    extra = ["roles"] if name == "KNS_PersonToPosition" else []
    feed.bills[500] = feed.bill(500, "חדש")
    feed.votes[9], feed.results[9] = feed.vote(9, 3), {1: 7}
    before = (await client.get("/api/checked")).json()["at"]
    run = await feed.sync()
    assert run.outcome is SyncOutcome.failed and list(run.failed) == [step, *extra]
    assert run.retried == (4 if step == "laws" else 2 + 2 * len(extra)), "the list of laws is tried longer"
    assert await count(db, KnessetSession) == 2 and await count(db, BillCounts) == 1
    assert await count(db, FinalVote) == (3 if step in ("sessions", "counts", "roles") else 2)
    # The site speaks of the laws alone.
    assert await count(db, Decision) == LAWS + (step != "laws")
    after = (await client.get("/api/checked")).json()
    assert (after["at"] == before) == (step == "laws") and not after["stale"]


async def test_our_list_that_no_longer_fits_stops_nothing(feed, db, client, lists):
    old = (KnownRepeal(5, 6, date(2024, 1, 2), "https://x"),), (KnownValidity(7, Scope.whole, validity.fingerprint("תקציר"), quote="תקציר"),)
    lists(*old)
    await feed.sync()
    lists(old[0], (*old[1], KnownValidity(12345, Scope.none, "")))
    feed.bills[500] = feed.bill(500, "חדש")
    before = (await client.get("/api/checked")).json()["at"]
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and run.report["warnings"] == ["bill 12345 is not stored"]
    assert "NEEDS FIXING" in lines(run)[2]
    assert (await shown(client, 500, db))["awaiting_check"]
    assert await count(db, Repeal) == 1 and await count(db, Validity) == 1
    after = (await client.get("/api/checked")).json()
    assert after["at"] > before and not after["stale"]


async def test_says_when_the_laws_were_not_checked_for_two_days(feed, db, client):
    for run in await db.scalars(select(SyncRun)):
        run.laws_checked_at -= timedelta(hours=49)
    await db.commit()
    assert (await client.get("/api/checked")).json()["stale"] is True


async def test_says_nothing_before_the_first_check(db, client):
    assert (await client.get("/api/checked")).json() == {"at": None, "stale": False}


def test_reads_the_results_of_new_and_changed_votes_and_a_seventh_of_the_rest():
    first = date(2026, 1, 1)
    then = datetime(2024, 1, 1, 10, tzinfo=UTC)
    same, unknown = StoredVote(then, {}), StoredVote(None, {})
    votes = [Feed.vote(n, n) for n in range(700)]
    week = [{v["Id"] for v in votes if must_read(v, same, first + timedelta(n))} for n in range(ROUND_DAYS)]
    assert [len(day) for day in week] == [100] * 7 and len(set().union(*week)) == 700
    turn = first.toordinal() % ROUND_DAYS
    other = Feed.vote(turn + 1, 1)
    assert not must_read(other, same, first) and not must_read(other, unknown, first)
    assert must_read(other, None, first)
    assert must_read(other | {"LastUpdatedDate": "2025-01-01T00:00:00+02:00"}, same, first)


async def test_a_vote_that_changed_without_a_new_date_is_reported(feed, db, monkeypatch):
    monkeypatch.setattr("app.votes.must_read", lambda *_: True)
    feed.results[7] = {1: 8}
    feed.results[8] = {1: 9}
    feed.votes[8] = feed.vote(8, 2, updated="2025-01-01T00:00:00+02:00")
    run = await feed.sync()
    assert run.report["votes_changed_without_a_date"] == [1]
    assert set(await db.scalars(select(VoteRecord.result))) == {VoteResult.against, VoteResult.abstained}


async def test_results_that_were_not_read_stay(feed, db, monkeypatch):
    monkeypatch.setattr("app.votes.must_read", lambda *_: False)
    feed.results.clear()
    assert (await feed.sync()).outcome is SyncOutcome.success
    assert not [a for a in feed.asked if "PlenumVoteResult" in a]
    assert sorted(r.value for r in await db.scalars(select(VoteRecord.result))) == ["against", "for"]


async def test_a_run_that_died_is_closed_by_the_next(feed, db):
    class Killed(BaseException):
        pass

    def die(_):
        raise Killed
    with pytest.raises(Killed):
        await run_sync(httpx.AsyncClient(transport=httpx.MockTransport(die)))
    assert (await db.scalars(select(SyncRun.outcome).order_by(SyncRun.id))).all()[-1] is SyncOutcome.running
    await feed.sync()
    db.expire_all()
    runs = (await db.scalars(select(SyncRun).order_by(SyncRun.id))).all()
    assert [r.outcome.value for r in runs] == ["success", "failed", "success"] and "run" in runs[1].failed


def past(hours, *failed) -> SyncRun:
    at = datetime.now(UTC) - timedelta(hours=hours)
    return SyncRun(started_at=at, finished_at=at, failed=dict.fromkeys(failed, "x"),
                   outcome=SyncOutcome.failed if failed else SyncOutcome.success)


@pytest.mark.parametrize("failures,hours", [(0, 20), (1, 1), (2, 2), (3, 4), (4, 8), (7, 8)])
async def test_waits_longer_after_every_failure(db, failures, hours):
    assert await next_run_at(db) is None
    db.add_all([past(30, "laws"), past(20), *(past(n + 1, "votes") for n in range(failures))])
    await db.commit()
    last = datetime.now(UTC) - timedelta(hours=1 if failures else 20)
    assert abs(await next_run_at(db) - last - timedelta(hours=hours)) < timedelta(minutes=1)


@pytest.mark.parametrize("runs,days", [
    ([past(24, "votes"), past(48, "votes")], 3),
    ([past(24, "votes")], None),
    ([past(24, "votes"), past(25), past(48, "votes"), past(72, "votes")], None),  # it worked yesterday
    ([past(24, "laws"), past(48, "votes"), past(72, "votes"), past(96)], 3),  # unknown for one day
])
async def test_a_step_that_fails_for_days_comes_first(db, runs, days):
    db.add_all([SyncRun(started_at=r.started_at, finished_at=r.finished_at, failed=r.failed, outcome=r.outcome) for r in runs])
    await db.commit()
    found = await failing(db, {"votes": "x"}, datetime.now(UTC))
    assert (found[0]["days"] if found else None) == days


@pytest.mark.parametrize("enabled,name,runs", [(False, ":memory:", 0), (True, "", 0), (True, "golden_age", 0), (True, ":memory:", 1)])
async def test_runs_only_when_its_database_is_named(db, monkeypatch, enabled, name, runs):
    monkeypatch.setattr(settings.sync, "enabled", enabled)
    monkeypatch.setattr(settings.sync, "database", name)
    ran = []

    async def once():
        ran.append(1)
        raise RuntimeError("the feed is down")
    monkeypatch.setattr(sync, "run_sync", once)
    async with lifespan(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/health")).status_code == 200
        await asyncio.sleep(0.05)
    assert len(ran) == runs


async def test_an_address_with_a_very_long_name_is_a_page(tmp_path, monkeypatch):
    import importlib
    import app.main as main
    (tmp_path / "index.html").write_text("page")
    monkeypatch.setattr(settings, "static_dir", tmp_path)
    served = importlib.reload(main).app
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=served), base_url="http://test") as client:
            for path in ("/" + "a" * 300, "/laws/" + "%D7%90" * 200, "/a%00b", "/laws"):
                answer = await client.get(path)
                assert (answer.status_code, answer.text) == (200, "page"), path
    finally:
        monkeypatch.undo()
        importlib.reload(main)


@pytest.mark.parametrize("step,writer", [
    ("laws", "write_laws"), ("votes", "write_votes"), ("sessions", "write_sessions"), ("counts", "write_bill_counts"),
])
async def test_a_step_that_cant_be_written_leaves_what_was_there(feed, db, monkeypatch, step, writer):
    real = getattr(sync, writer)

    async def fails_at_the_end(db, read):
        await real(db, read)
        raise RuntimeError("the database said no")
    monkeypatch.setattr(sync, writer, fails_at_the_end)
    feed.bills[500] = feed.bill(500, "חדש")
    feed.votes[9], feed.results[9] = feed.vote(9, 3), {1: 7}
    run = await feed.sync()
    assert run.outcome is SyncOutcome.failed and list(run.failed) == [step]
    assert await count(db, Decision) == LAWS + (step != "laws")
    assert await count(db, FinalVote) == (2 if step in ("laws", "votes") else 3)
    assert await count(db, KnessetSession) == 2 and await count(db, BillCounts) == 1


async def test_our_lists_failing_for_any_other_reason_is_a_warning(feed, db, monkeypatch):
    async def broken(_):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(sync, "apply_lists", broken)
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and run.report["warnings"] == ["RuntimeError: unexpected"]


async def test_a_summary_that_changed_overnight_keeps_the_end_and_comes_first(feed, db, client, lists):
    feed.bills[5]["SummaryLaw"] = "החוק נקבע עד 31.3.2024."
    lists(known_validity=(KnownValidity(5, Scope.whole, validity.fingerprint("החוק נקבע עד 31.3.2024."), date(2024, 3, 31), "עד 31.3.2024"),))
    assert not (await feed.sync()).report["other_ends"]
    feed.bills[5]["SummaryLaw"] = "החוק נקבע עד 31.7.2026."
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and not run.report["warnings"]
    assert run.report["other_ends"] == [{"bill": 5, "ours": "2024-03-31", "summary": ["2026-07-31"]}]
    assert lines(run)[3] == "- 5: ours is 2024-03-31, the summary has 2026-07-31"
    said = (await shown(client, 5, db))["validity"]
    assert (said["valid_until"], said["quote"], said["summary_changed"]) == ("2024-03-31", None, True)


@pytest.mark.parametrize("part,looked_up", [("failing", "failing"), ("waiting", "what_to_check"), ("no_final_vote", "without_final_vote"), ("still_missing", "missing_laws")])
async def test_a_report_that_fails_loses_nothing(feed, db, client, monkeypatch, part, looked_up):
    async def broken(*_):
        raise RuntimeError("no report")
    monkeypatch.setattr(sync, looked_up, broken)
    feed.bills[500] = feed.bill(500, "חדש")
    before = (await client.get("/api/checked")).json()["at"]
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and run.finished_at and [n["bill"] for n in run.report["new"]] == [500]
    assert part in run.report["warnings"][0] and "no report" in "\n".join(lines(run))
    assert (await client.get("/api/checked")).json()["at"] > before


async def test_a_report_that_cant_be_saved_loses_nothing(feed, db, monkeypatch):
    async def unsaveable(*_):
        return {1, 2}
    monkeypatch.setattr(sync, "what_to_check", unsaveable)
    feed.bills[500] = feed.bill(500, "חדש")
    run = await feed.sync()
    db.expire_all()
    stored = await db.get_one(SyncRun, run.id)
    assert stored.outcome is SyncOutcome.success and stored.laws_checked_at and stored.report["new"]


async def test_a_missing_law_is_in_every_report_until_it_returns_or_is_looked_into(feed, db, monkeypatch):
    gone = feed.bills.pop(1)
    today = datetime.now(UTC).date().isoformat()
    for _ in range(3):
        run = await feed.sync()
        assert run.report["still_missing"] == [{"bill": 1, "title": "חוק 1", "since": today}]
        assert f"- 1 · חוק 1 · since {today}" in lines(run)
    with monkeypatch.context() as patch:
        patch.setitem(open_questions.REVIEWED_MISSING, 1, "merged into another bill")
        assert (await feed.sync()).report["still_missing"] == []
        assert (await law(db, 1)).missing_since
    feed.bills[1] = gone
    assert (await feed.sync()).report["still_missing"] == []


@pytest.mark.parametrize("lists_fit", [True, False])
async def test_a_repeal_that_is_gone_from_the_feed_says_nothing_until_it_returns(feed, db, client, lists, lists_fit):
    repealing = feed.bills[500] = feed.bill(500, "חוק 5 (ביטול)", term=26)
    await feed.sync()
    if not lists_fit:
        lists(known_validity=(KnownValidity(12345, Scope.none, ""),))
    assert (await shown(client, 5, db))["maybe_repealed_by"]
    del feed.bills[500]
    run = await feed.sync()
    assert bool(run.report["warnings"]) is not lists_fit
    assert (await shown(client, 5, db))["maybe_repealed_by"] is None
    assert run.report["waiting"][0]["look"] == ["is named as the repeal of 5, but is gone from the feed itself, so nothing is shown on it"]
    feed.bills[500] = repealing
    run = await feed.sync()
    assert (await shown(client, 5, db))["maybe_repealed_by"] and run.report["waiting"][0]["look"] == ["is named as the repeal of 5"]


async def test_the_report_says_when_the_laws_were_not_read_or_saved(feed, db):
    assert "0 new, 0 changed, 0 gone missing" in "\n".join(lines(await feed.sync()))
    feed.down["KNS_Bill"] = 500
    said = "\n".join(lines(await feed.sync()))
    assert "THE LAWS WERE NOT READ" in said and "None" not in said and "We have 120" in said
    feed.down.clear()
    del feed.bills[1], feed.bills[2]
    said = "\n".join(lines(await feed.sync()))
    assert "THE LAWS WERE READ (118) BUT NOT SAVED" in said and "None" not in said


async def test_a_step_that_takes_too_long_is_stopped(feed, db, monkeypatch):
    usual = sync.STEP_LIMIT_SECONDS

    # Only this step gets the short limit, so that a slow machine doesn't stop the others: it is
    # called just before its limit is read, and starts just after.
    def endless(*_):
        monkeypatch.setattr(sync, "STEP_LIMIT_SECONDS", 0.2)

        async def wait():
            monkeypatch.setattr(sync, "STEP_LIMIT_SECONDS", usual)
            await asyncio.Event().wait()
        return wait()
    monkeypatch.setattr(sync, "read_votes", endless)
    run = await feed.sync()
    assert list(run.failed) == ["votes"] and "was stopped" in run.failed["votes"]
    assert run.laws_checked_at and await count(db, FinalVote) == 2


async def test_the_other_results_are_not_asked_for_once_one_failed(feed, monkeypatch):
    real, stopped = votes.read_list, []

    async def one_fails(client, name, **query):
        if name != "KNS_PlenumVoteResult":
            return await real(client, name, **query)
        if query["filter"] == "VoteID eq 10":
            raise httpx.ConnectError("no")
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.append(name)
            raise
    monkeypatch.setattr(votes, "read_list", one_fails)
    for n in range(10, 100):
        feed.votes[n] = feed.vote(n, n)
    assert list((await feed.sync()).failed) == ["votes"]
    assert 0 < len(stopped) <= votes.PARALLEL_REQUESTS


async def role_reads(db) -> int:
    return await db.scalar(select(func.count()).select_from(RoleRead).where(RoleRead.older.is_(False)))


async def test_roles_are_a_step_of_their_own(feed, db, client):
    assert (await client.get("/api/legislators/1")).json()["roles"][0]["title"] == "שרת האוצר"
    first = (await client.get("/api/legislators/1")).json()["checked_on"]
    assert first
    feed.down = {"KNS_Committee": 500}
    run = await feed.sync()
    assert list(run.failed) == ["roles"] and run.laws_checked_at
    assert await role_reads(db) == 1
    page = (await client.get("/api/legislators/1")).json()
    assert [r["title"] for r in page["roles"]] == ["שרת האוצר"] and page["checked_on"] == first

    # What can't be placed is named, and the rest is saved.
    feed.down = {}
    feed.roles += [feed.role(11, 999, DutyDesc="תפקיד חדש"), feed.role(12, 66, CommitteeID=1)]
    run = await feed.sync()
    assert not run.failed and len((await client.get("/api/legislators/1")).json()["roles"]) == 2
    assert "unknown position 999, תפקיד חדש" in "\n".join(lines(run))


async def test_a_minister_who_left_the_knesset_stays_a_person_and_is_no_member(feed, db, client):
    ministry = (await client.get("/api/legislators/1")).json()["roles"][0]["ministry"]["id"]
    feed.roles += [feed.role(20, 39, PersonID=2, DutyDesc="שר בלי תיק", GovMinistryName="בלי תיק", GovMinistryID=9),
                   feed.role(21, 39, PersonID=2, DutyDesc="שר נוסף במשרד האוצר", GovMinistryID=5, GovMinistryName="משרד האוצר",
                             KNS_Person={"FirstName": "רון", "LastName": "לוי"})]
    for _ in range(2):  # the votes are written again before the roles
        assert not (await feed.sync()).failed
        assert [m["id"] for m in (await client.get("/api/legislators")).json()] == [1]
        assert (await client.get("/api/legislators/2")).status_code == 404
        holders = (await client.get(f"/api/ministries/{ministry}")).json()["holders"]
        assert {(h["name"], h["is_member"]) for h in holders} == {("דנה כהן", True), ("רון לוי", False)}
    vote = (await client.get(f"/api/laws/{(await law(db, 1)).id}/vote")).json()["vote"]
    assert [m["id"] for f in vote["factions"] for m in f["members"]] == [1]


async def everything_else(db) -> list:
    db.expire_all()
    found = []
    for model in (Decision, FinalVote, VoteRecord, KnessetSession, BillCounts, SyncRun):
        found += [[getattr(row, c.key) for c in model.__table__.columns] for row in await db.scalars(
            select(model).order_by(*model.__table__.primary_key))]
    return found


async def test_the_roles_alone_are_not_a_daily_check(feed, db, client, monkeypatch, capsys):
    def only_roles():
        return run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    before, due = await everything_else(db), await next_run_at(db)
    checked = (await client.get("/api/checked")).json()
    feed.roles = [feed.role(10, 57, DutyDesc="שרת הבריאות", GovMinistryID=5, GovMinistryName="משרד הבריאות", GovernmentNum=37),
                  feed.role(11, 999, DutyDesc="תפקיד חדש"),
                  feed.role(12, 50, DutyDesc="סדן ראש הממשלה", GovMinistryID=6, GovMinistryName="משרד ראש הממשלה", GovernmentNum=37)]
    feed.bills[500] = feed.bill(500, "חדש")
    feed.asked.clear()
    result = await only_roles()
    read, counts = result["covered"]
    assert result["older"][1]["roles"] == 0
    assert counts == {"roles": 2, "new": 1, "changed": 1, "gone": 0}
    text = "\n".join(role_lines(read, counts))
    assert "2 roles: 1 new, 1 changed, 0 gone." in text and "position 999" in text and "סדן ראש הממשלה" in text
    assert {asked.split()[0] for asked in feed.asked} == {"KNS_Position", "KNS_Committee", "KNS_PersonToPosition"}
    assert older_reads(feed) == 1, "whatever the week says"
    assert await role_reads(db) == 2
    assert await everything_else(db) == before and await next_run_at(db) == due
    assert (await client.get("/api/checked")).json() == checked

    # A failure saves nothing, not even the day, and the command ends with an error.
    feed.down = {"KNS_Committee": 500}
    monkeypatch.setattr("scripts.sync.run_roles", only_roles)
    async def stay_open(_):
        pass
    monkeypatch.setattr("app.db.DatabaseHandler.dispose", stay_open)
    assert await import_roles() == 1
    said = capsys.readouterr().out
    assert said.count("FAILED, and nothing of this part was saved") == 2
    assert await role_reads(db) == 2 and await count(db, Role) == 2


async def test_the_roles_alone_on_a_site_that_was_never_checked(feed, db, client):
    await db.execute(delete(SyncRun))
    await db.execute(delete(RoleRead))
    await db.commit()
    assert (await client.get("/api/legislators/1")).json()["checked_on"] is None
    assert await run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    assert (await client.get("/api/legislators/1")).json()["checked_on"]
    assert await next_run_at(db) is None, "the first daily check is still due now"


async def test_the_command_says_when_a_sync_is_running(monkeypatch, capsys):
    async def busy():
        return None
    monkeypatch.setattr("scripts.sync.run_roles", busy)
    assert await import_roles() == 1 and "another sync is running" in capsys.readouterr().out


def older_reads(feed) -> int:
    return sum("KNS_PersonToPosition" in asked and "KnessetNum lt 25" in asked for asked in feed.asked)


async def test_older_roles_are_read_once_a_week_and_never_fail_the_run(feed, db, client):
    assert await db.scalar(select(func.count()).select_from(RoleRead).where(RoleRead.older)) == 1  # by the first run
    run = await feed.sync()
    assert older_reads(feed) == 0 and run.report["older_roles"] == {}

    feed.older_roles = [feed.role(70, 57, DutyDesc="שרת החינוך", KnessetNum=20, GovMinistryID=3, GovMinistryName="משרד החינוך", GovernmentNum=34,
                                  StartDate="2015-05-14T00:00:00+03:00", FinishDate="2016-01-01T00:00:00+02:00")]
    old = datetime.now(UTC) - timedelta(days=8)
    await db.execute(update(RoleRead).where(RoleRead.older).values(read_at=old))
    await db.commit()
    real = feed.rows

    def broken(name, filter_):
        if name == "KNS_PersonToPosition" and "KnessetNum lt 25" in filter_:
            raise httpx.ConnectError("down")
        return real(name, filter_)
    feed.rows = broken
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and "failed" in run.report["older_roles"]
    assert "FAILED. They are tried again every day" in "\n".join(lines(run))
    assert (await client.get("/api/legislators/1")).json()["older_checked_on"] == votes.israeli_day(old).isoformat()

    feed.rows = real
    run = await feed.sync()  # not a week later, since the last one failed
    assert older_reads(feed) == 1 and run.report["older_roles"]["new"] == 1
    assert "1 roles: 1 new, 0 changed, 0 gone" in "\n".join(lines(run))
    page = (await client.get("/api/legislators/1")).json()
    assert {r["title"]: r["older"] for r in page["roles"]} == {"שרת האוצר": False, "שרת החינוך": True}

    # Neither the daily step nor the command touches them.
    feed.older_roles = []
    assert not (await feed.sync()).failed
    assert (await client.get("/api/legislators/1")).json()["roles"] == page["roles"]


async def test_one_part_of_the_roles_can_fail_alone(feed, db, client):
    def only_roles():
        return run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    feed.older_roles = [feed.role(70, 43, KnessetNum=24, StartDate="2021-04-06T00:00:00+03:00", FinishDate="2022-11-15T00:00:00+02:00"),
                        feed.role(71, 45, KnessetNum=24, DutyDesc="ראש הממשלה", GovMinistryID=6, GovMinistryName="משרד ראש הממשלה", GovernmentNum=36,
                                  StartDate="2022-07-01T00:00:00+03:00", FinishDate="2022-11-15T00:00:00+02:00")]
    real = feed.rows

    def without_present_roles(name, filter_):
        if name == "KNS_PersonToPosition" and "KnessetNum lt 25" not in filter_:
            raise httpx.ConnectError("down")
        return real(name, filter_)
    feed.rows = without_present_roles
    result = await only_roles()
    assert isinstance(result["covered"], Exception) and result["older"][1]["new"] == 1
    page = (await client.get("/api/legislators/1")).json()
    assert page["service"] == [{"start": "2021-04-06", "end": None}]

    # A daily run writes the votes and the periods of service anew, and leaves the earlier service.
    feed.rows = real
    vote = f"/api/laws/{(await law(db, 7)).id}/vote"
    before = (await client.get(vote)).json()["vote"]
    assert not (await feed.sync()).failed
    after = (await client.get("/api/legislators/1")).json()
    assert after["service"] == page["service"] and (after["votes"], after["totals"]) == (page["votes"], page["totals"])
    assert (await client.get(vote)).json()["vote"] == before


def of_the_past(feed, **more) -> list[dict]:
    """Someone who was only a member, in a Knesset of the past, and never had another role."""
    then = {"PersonID": 9, "KnessetNum": 8, "StartDate": "1974-01-21T00:00:00+02:00", "FinishDate": "1977-06-13T00:00:00+03:00",
            "KNS_Person": {"FirstName": "אדם", "LastName": "ישן"}} | more
    return [feed.role(90, 43, **then), feed.role(91, 54, FactionID=801, FactionName="סיעה ישנה", **then)]


async def test_a_member_of_the_past_stays_and_never_counts(feed, db, client):
    paths = ["/api/legislators", "/api/legislators/1", "/api/committees", "/api/government/without-a-page",
             *[f"/api/laws/{(await law(db, bill)).id}/vote" for bill in (1, 2, 3)]]

    async def answers():
        said = [(await client.get(path)).json() for path in paths]
        # When the feed and the older roles were last compared.
        for one in said:
            if isinstance(one, dict):
                for when in ("checked_at", "checked_on", "older_checked_on"):
                    one.pop(when, None)
        return said
    before = await answers()

    # The feed is wrong here: this service covers the day of the votes.
    feed.older_roles = of_the_past(feed, FinishDate="2025-01-01T00:00:00+02:00")
    result = await run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    assert result["older"][1]["roles"] == 0

    async def stored():
        return (await db.execute(select(Person.last_name, EarlierService.term, EarlierFaction.faction_name)
                                 .join(EarlierService, EarlierService.person_id == Person.id)
                                 .join(EarlierFaction, EarlierFaction.person_id == Person.id))).tuples().all()
    assert await stored() == [("ישן", 8, "סיעה ישנה")]
    assert await answers() == before

    # But they have a page, and are among everyone.
    page = (await client.get("/api/legislators/9")).json()
    assert not page["covered"] and (page["votes"], page["replaced"], page["totals"]["recorded"]) == ([], [], 0)
    assert [(f["term"], f["name"]) for f in page["factions"]] == [(8, "סיעה ישנה")]
    assert page["service"] == [{"start": "1974-01-21", "end": "2025-01-01"}]
    everyone = (await client.get("/api/members")).json()
    assert {m["id"]: m["knessets"] for m in everyone}[9] == [{"term": 8, "factions": ["סיעה ישנה"]}]
    assert {m["id"] for m in everyone} == {m["id"] for m in (await client.get("/api/legislators")).json()} | {9}

    # Every day writes the votes and the roles again.
    for _ in range(2):
        assert not (await feed.sync()).failed
        db.expire_all()
        assert await stored() == [("ישן", 8, "סיעה ישנה")]
        assert await answers() == before


async def test_whoever_left_the_feed_altogether_is_forgotten(feed, db):
    feed.roles += [feed.role(20, 39, PersonID=2, DutyDesc="שר בלי תיק", GovMinistryName="בלי תיק", GovMinistryID=9)]
    await feed.sync()
    assert await count(db, Person) == 2
    for id_ in range(100, 200):
        feed.roles.append(feed.role(id_, 66, CommitteeID=1))
    await feed.sync()
    feed.roles = [r for r in feed.roles if r["PersonID"] != 2]
    await feed.sync()
    assert await count(db, Person) == 1


async def test_nobodys_address_or_gender_is_asked_for(feed):
    await run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    assert feed.expanded == {"KNS_Person($select=Id,FirstName,LastName)"}


async def test_the_day_is_saved_before_the_long_read(feed, db):
    """So a read that is stopped, with the whole server, takes nothing of the day along."""
    await db.execute(update(RoleRead).where(RoleRead.older).values(read_at=datetime.now(UTC) - timedelta(days=8)))
    await db.commit()
    feed.bills[600] = feed.bill(600, "חדש")

    class Killed(BaseException):
        pass
    real = feed.rows

    def killed(name, filter_):
        if "KnessetNum lt 25" in filter_:
            raise Killed
        return real(name, filter_)
    feed.rows = killed
    with pytest.raises(Killed):
        await feed.sync()
    db.expire_all()
    last = (await db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(1))).one()
    assert last.outcome is SyncOutcome.success and last.new == 1 and await law(db, 600)


async def test_an_open_role_of_the_knesset_before_is_in_the_report(feed):
    feed.roles.append(feed.role(30, 66, KnessetNum=26, CommitteeID=1))
    text = "\n".join(lines(await feed.sync()))
    assert "Without an end, though a newer Knesset began" in text and "row 10, דנה כהן (1)" in text


async def test_the_older_roles_need_nothing_else(client, db):
    feed = Feed()
    feed.older_roles = of_the_past(feed)
    result = await run_roles(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))
    assert result["covered"][1]["new"] == 1 and result["older"][1]["roles"] == 0
    assert await count(db, EarlierFaction) == 1


async def test_no_answer_has_the_day_that_stands_for_an_open_end(feed, db, client):
    """What still runs is stored until 9999-12-31, which nobody may see."""
    feed.roles += [
        feed.role(42, 66, CommitteeID=1),
        feed.role(40, 39, DutyDesc="שר האוצר", GovMinistryName="משרד האוצר", GovMinistryID=9),
        feed.role(41, 39, PersonID=2, DutyDesc="שר בלי תיק", GovMinistryName="בלי תיק", GovMinistryID=8)]
    assert not (await feed.sync()).failed
    for model in (Role, ServicePeriod, FactionMembership):
        assert await db.scalar(select(func.max(model.end_date))) == date.max
    committees = list(await db.scalars(select(Role.committee_id).where(Role.committee_id.is_not(None)).distinct()))
    ministry = await db.scalar(select(Ministry.id).where(Ministry.name == "משרד האוצר"))
    paths = ["/api/legislators", "/api/legislators/1", "/api/committees", *[f"/api/committees/{id_}" for id_ in committees],
             f"/api/ministries/{ministry}", "/api/government/without-a-page",
             *[f"/api/laws/{(await law(db, bill)).id}/vote" for bill in (1, 2, 3)]]
    assert committees and ministry
    for path in paths:
        answer = await client.get(path)
        assert answer.status_code == 200 and len(answer.json()) and "9999" not in answer.text, path
