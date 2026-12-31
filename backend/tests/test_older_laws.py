"""The laws of every Knesset are listed, and only those from the 25th on get anything more."""
import asyncio
import gzip
import json
import random
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import delete, select

from app import older as older_module
from app import sync
from app.db import get_db_handler
from app.known_validity import KnownValidity
from app.models import BillCounts, Decision, DecisionSource, FinalVote, KnessetSession, OlderRead, RepealReview, Scope, SyncOutcome
from app.sync import next_run_at, run_older
from app.votes import stored_subject
from scripts.sync import lines
from scripts.tag import laws_to_analyse

from .test_sync import LAWS, count, law, lists, shown  # noqa: F401 - a fixture
from .test_sync import feed as synced_feed  # noqa: F401

OLD = range(1001, 1301)
WORDS = "חוק לתיקון פקודת הביטוח הלאומי מס הכנסה רשויות מקומיות הוראת שעה תקציב המדינה בחירות לכנסת ולראש הממשלה עובדים שכר מינימום".split()


@pytest.fixture
async def feed(synced_feed, db):  # noqa: F811
    """With the covered laws stored, and no older Knesset ever read."""
    await db.execute(delete(OlderRead))
    await db.commit()
    return synced_feed


def add_older(feed, summary=None):
    for n in OLD:
        feed.bills[n] = feed.bill(n, f"חוק ישן {n} (הוראת שעה) (ביטול), התש״ח–1948", summary=summary, term=1 + n % 24)
        feed.bills[n]["PublicationDate"] = "1951-01-02T00:00:00+02:00"


async def command(feed):
    feed.asked.clear()
    return await run_older(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))


async def next_day(feed, db):
    db.expire_all()
    for row in await db.scalars(select(OlderRead)):
        row.read_at = row.read_at and row.read_at - timedelta(days=1)
        row.failing_since = row.failing_since and row.failing_since - timedelta(days=1)
    await db.commit()
    return await feed.sync()


@pytest.fixture
async def older(feed, db):
    """After the first import by hand, and a daily run."""
    add_older(feed)
    feed.votes[9], feed.results[9] = feed.vote(9, OLD[0]), {1: 7}
    result = await command(feed)
    assert (len(result.new), len(result.read), result.failed) == (300, 24, {})
    return await next_day(feed, db)


async def age(db, **days):
    """Make the reads of these Knessets older, as in k20=9."""
    db.expire_all()
    for name, n in days.items():
        row = await db.get(OlderRead, int(name[1:]))
        row.read_at -= timedelta(days=n)
        if row.failing_since:
            row.failing_since -= timedelta(days=n)
    await db.commit()


async def test_older_laws_bring_only_themselves(feed, db, client, older):
    # What the site says about the run is about the covered laws.
    assert (older.outcome, older.new, older.feed_count, older.our_count) == (SyncOutcome.success, 0, LAWS, LAWS)
    assert await count(db, Decision) == LAWS + 300
    # A vote on an older law is there in the feed, and still nobody asks for it.
    assert await count(db, FinalVote) == 2 and not [a for a in feed.asked if a.endswith("VoteID eq 9")]
    assert set(await db.scalars(select(KnessetSession.term))) == {25, 26} and set(await db.scalars(select(BillCounts.term))) == {25}
    assert (await stored_subject(db)).terms == [25]
    assert await count(db, RepealReview) == 0
    old = await law(db, OLD[0])
    assert (old.found_at, old.awaiting_check, old.vote_checked_at, old.maybe_repealed_by_id) == (None, False, None, None)
    r = older.report
    assert not r["new"] and not r["waiting"] and not r["ends_to_read"] and not set(r["no_final_vote"]) & set(OLD)


async def test_a_daily_run_reads_the_four_that_wait_longest(feed, db, older):
    assert [k["term"] for k in older.report["older"]["read"]] == [24, 23, 22, 21]
    assert [k["term"] for k in (await next_day(feed, db)).report["older"]["read"]] == [20, 19, 18, 17]
    await age(db, k3=9, k24=8)
    assert [k["term"] for k in (await next_day(feed, db)).report["older"]["read"]] == [3, 24, 16, 15]
    assert not (await next_day(feed, db)).report["older_not_read"]["never"]


async def test_a_new_database_fills_in_a_week(feed, db):
    add_older(feed)
    first = await next_day(feed, db)
    assert first.report["older"]["new"] == len([b for b in feed.bills.values() if b["KnessetNum"] in (21, 22, 23, 24)])
    assert len(first.report["older"]["some"]) == 20 and first.report["older_not_read"]["never"] == list(range(1, 21))
    said = "\n".join(lines(first))
    assert "Older Knessets read: 24 (" in said and "Older Knessets never read yet: 1, 2, 3" in said
    for _ in range(5):
        last = await next_day(feed, db)
    assert await count(db, Decision) == LAWS + 300 and not last.report["older_not_read"]["never"]


async def test_a_knesset_that_fails_costs_only_itself(feed, db, client):
    add_older(feed)
    feed.bills[500] = feed.bill(500, "חדש")
    feed.down["KnessetNum eq 23"] = 500
    run = await next_day(feed, db)
    # The run is a success, with its new law, and the next one doesn't wait longer or shorter.
    assert run.outcome is SyncOutcome.success and not run.failed and run.new == 1
    assert (await next_run_at(db)) - datetime.now(timezone.utc) > timedelta(hours=19)
    assert not (await client.get("/api/checked")).json()["stale"]
    assert [k["term"] for k in run.report["older"]["read"]] == [24, 22, 21]
    [behind] = run.report["older_not_read"]["failing"]
    assert (behind["term"], behind["read"]) == (23, None) and "500" in behind["why"]
    assert "- Knesset 23: never read, failing since" in "\n".join(lines(run))
    # The next day it comes after the four whose turn it is, and doesn't take a place.
    run = await next_day(feed, db)
    assert [k["term"] for k in run.report["older"]["read"]] == [20, 19, 18, 17] and run.report["older_not_read"]["failing"]
    feed.down.clear()
    run = await next_day(feed, db)
    assert [k["term"] for k in run.report["older"]["read"]] == [16, 15, 14, 13, 23] and not run.report["older_not_read"]["failing"]


@pytest.mark.parametrize("days,late", [(11, False), (13, True)])
async def test_a_knesset_not_read_for_two_weeks_comes_first(feed, db, older, days, late):
    feed.down["KnessetNum eq 7"] = 500
    await age(db, k7=days)
    run = await next_day(feed, db)
    assert [k["term"] for k in run.report["older_not_read"]["late"]] == ([7] if late else [])
    assert lines(run)[2].startswith("OLDER KNESSETS NOT READ") is late


async def test_runs_on_the_same_day_read_no_more_older_laws(feed, db):
    add_older(feed)
    feed.down["KNS_KnessetDates"] = 500
    assert [k["term"] for k in (await feed.sync()).report["older"]["read"]] == [24, 23, 22, 21]
    assert (await feed.sync()).report["older"]["read"] == []
    feed.down["KNS_Bill"] = 500
    await next_day(feed, db)
    assert len([a for a in feed.asked if a.startswith("KNS_Bill ")]) == 5, "only the newer laws were asked for"


async def test_a_feed_that_refuses_is_not_asked_again(feed, db):
    add_older(feed)
    feed.down["KnessetNum eq 24"] = 473
    result = await command(feed)
    assert list(result.failed) == [24] and not result.read and len(feed.asked) == 1


async def test_an_empty_answer_is_not_a_read(feed, db):
    add_older(feed)
    kept = {n: b for n, b in feed.bills.items() if b["KnessetNum"] != 20}
    feed.bills, everything = kept, feed.bills
    assert "has no laws" in (await command(feed)).failed[20]
    feed.bills = everything
    assert list((await command(feed)).read) == [20]


async def test_the_command_goes_on_from_where_it_stopped(feed, db):
    add_older(feed)
    feed.down["KnessetNum eq 9"] = 500
    assert list((await command(feed)).failed) == [9]
    feed.down.clear()
    result = await command(feed)
    assert list(result.read) == [9] and len(feed.asked) == 1
    assert not (await command(feed)).read and not feed.asked


async def test_the_older_laws_have_a_time_limit_each_day(feed, db, monkeypatch):
    real = older_module.read_laws

    async def slow(client, term):
        if term == 22:
            await asyncio.Event().wait()
        return await real(client, term)
    monkeypatch.setattr(older_module, "read_laws", slow)
    monkeypatch.setattr(sync, "DAILY_LIMIT_SECONDS", 0.5)
    add_older(feed)
    run = await next_day(feed, db)
    assert run.outcome is SyncOutcome.success and [k["term"] for k in run.report["older"]["read"]] == [24, 23]
    assert [k["why"] for k in run.report["older_not_read"]["failing"]] == ["the time for today was up"]


async def test_the_whole_older_step_failing_is_a_warning(feed, db, monkeypatch):
    async def broken(*_):
        raise RuntimeError("no")
    monkeypatch.setattr(sync, "due_today", broken)
    run = await next_day(feed, db)
    assert run.outcome is SyncOutcome.success and run.report["warnings"] == ["the older laws: RuntimeError: no"]


async def test_an_older_law_changes_like_any_other(feed, db, older):
    feed.bills[OLD[0]]["SummaryLaw"] = "תקציר"
    await age(db, **{f"k{feed.bills[OLD[0]]['KnessetNum']}": 9})
    run = await next_day(feed, db)
    assert not run.report["changed"] and run.report["older"]["changed"] == 1
    assert (await law(db, OLD[0])).official_summary == "תקציר"


async def test_a_new_knesset_needs_no_code(feed, db, older):
    feed.bills[2000] = feed.bill(2000, "חוק ראשון", term=27)
    run = await next_day(feed, db)
    assert [n["bill"] for n in run.report["new"]] == [2000]
    assert (await law(db, 2000)).awaiting_check and (await stored_subject(db)).terms == [25, 27]


# The real sizes of the 21st, 22nd and 20th Knessets.
@pytest.mark.parametrize("size,gone,fails", [(3, 2, False), (3, 3, True), (6, 4, False), (6, 5, True), (625, 6, False), (625, 7, True)])
async def test_the_limit_for_missing_laws_in_one_knesset(feed, db, size, gone, fails):
    add_older(feed)
    feed.bills = {n: b for n, b in feed.bills.items() if b["KnessetNum"] != 20}
    for n in range(size):
        feed.bills[5000 + n] = feed.bill(5000 + n, f"חוק {n}", term=20)
    await command(feed)
    for n in range(gone):
        del feed.bills[5000 + n]
    await age(db, k20=9)
    run = await next_day(feed, db)
    db.expire_all()
    marked = len((await db.scalars(select(Decision).where(Decision.missing_since.is_not(None)))).all())
    assert (marked, bool(run.report["older_not_read"]["failing"])) == (0 if fails else gone, fails)
    if fails:
        # Without any the read itself isn't believed.
        said = f"{gone} of our {size} laws" if gone < size else "has no laws"
        assert said in run.report["older_not_read"]["failing"][0]["why"]


async def test_newer_laws_keep_their_own_limit(feed, db, older):
    del feed.bills[1], feed.bills[2]
    assert "2 of our 120 laws" in (await next_day(feed, db)).failed["laws"]


@pytest.mark.parametrize("was,now", [(19, 3), (3, 19)])
async def test_a_law_that_moved_to_another_knesset_is_not_missing(feed, db, was, now):
    add_older(feed)
    feed.bills[5000] = feed.bill(5000, "חוק נודד", term=was)
    feed.bills[5001] = feed.bill(5001, "חוק אחר", term=was)
    await command(feed)
    feed.bills[5000]["KnessetNum"] = now
    await age(db, **{f"k{was}": 9})
    run = await next_day(feed, db)
    moved = await law(db, 5000)
    assert (moved.term, moved.missing_since) == (now, None) and not run.report["still_missing"]
    assert not run.report["older_not_read"]["failing"]


async def test_a_law_can_move_to_or_from_the_covered_knessets(feed, db, older):
    feed.bills[OLD[0]]["KnessetNum"], feed.bills[1]["KnessetNum"] = 25, 24
    run = await next_day(feed, db)
    assert run.outcome is SyncOutcome.success and not run.report["still_missing"]
    came = await law(db, OLD[0])
    assert (came.term, came.awaiting_check) == (25, True)
    assert (await law(db, 1)).term == 24


async def test_an_older_law_that_seems_repealed_says_so(feed, db, client, older):
    feed.bills[1400] = feed.bill(1400, "חוק ותיק", term=20)
    feed.bills[1401] = feed.bill(1401, "חוק 5", term=20)
    feed.bills[500] = feed.bill(500, "חוק ותיק (ביטול)", term=26)
    feed.bills[501] = feed.bill(501, "חוק 5 (ביטול)", term=26)
    feed.bills[1400]["KnessetNum"] = feed.bills[1401]["KnessetNum"] = 24
    await age(db, k24=9)
    await next_day(feed, db)
    run = await next_day(feed, db)
    look = {w["bill"]: w["look"][0] for w in run.report["waiting"]}
    # Two laws have the other name, one of them old, so nobody knows which is meant.
    assert (look[500], look[501]) == ("is named as the repeal of 1400", "is named as the repeal of 5, 1401, so nothing is shown on them")
    said = {i["title"]: i.get("maybe_repealed_by") for i in (await client.get("/api/laws")).json() if "maybe_repealed_by" in i}
    assert list(said) == ["חוק ותיק"] and said["חוק ותיק"]["title"] == "חוק ותיק (ביטול)"
    assert not (await law(db, 1400)).awaiting_check
    del feed.bills[500]
    await next_day(feed, db)
    assert (await law(db, 1400)).maybe_repealed_by_id is None


async def test_an_older_law_is_never_analysed(feed, db):
    add_older(feed, summary="תקציר")
    await command(feed)
    ids = [(await law(db, bill)).id for bill in (OLD[0], 1)]
    assert await laws_to_analyse(get_db_handler(), None, None) and ids[0] not in await laws_to_analyse(get_db_handler(), None, None)
    assert await laws_to_analyse(get_db_handler(), None, ids) == [ids[1]]


async def test_an_entry_for_an_older_law_does_not_fit(feed, db, lists, older):
    lists(known_validity=(KnownValidity(OLD[0], Scope.none, ""),))
    assert (await next_day(feed, db)).report["warnings"] == [f"bill {OLD[0]} is not stored"]


async def test_the_list_has_every_law_newest_first_without_empty_fields(feed, db, client, older):
    feed.bills[1500] = feed.bill(1500, "חוק בלי תאריך", term=3)
    feed.bills[1500]["PublicationDate"] = None
    await age(db, k3=9)
    await next_day(feed, db)
    laws = (await client.get("/api/laws")).json()
    assert len(laws) == LAWS + 301
    days = [i.get("published_at", "") for i in laws]
    assert days == sorted(days, reverse=True) and laws[-1] == {"id": laws[-1]["id"], "title": "חוק בלי תאריך", "term": 3, "lean": "not_analysed"}
    assert laws[-2]["published_at"] == "1951-01-01T22:00:00Z" and set(laws[-2]) == {"id", "title", "term", "published_at"}


async def test_a_law_that_waits_for_its_publication_is_the_newest(db, client):
    for n, (term, day) in enumerate([(26, 3), (26, None), (25, 9), (3, None), (26, None)], 1):
        db.add(Decision(source=DecisionSource.knesset_law, external_id=str(n), title=f"חוק {n}", source_url="x", documents=[], term=term,
                        published_at=day and datetime(2026, 12 if term == 26 else 1, day, tzinfo=timezone.utc), tags=[]))
    await db.commit()
    # Of an earlier Knesset, without a date: last.
    assert [law["title"][-1] for law in (await client.get("/api/laws")).json()] == ["5", "2", "1", "3", "4"]


async def test_an_unchanged_list_is_not_sent_again(feed, db, client):
    for path in ("/api/laws", "/api/laws/summaries"):
        first = await client.get(path)
        tag = first.headers["etag"]
        assert first.headers["cache-control"] == "no-cache"
        again = await client.get(path, headers={"If-None-Match": f'"other", {tag}'})
        assert (again.status_code, again.content, again.headers["etag"]) == (304, b"", tag)
        assert (await client.get(path, headers={"If-None-Match": '"other"'})).status_code == 200
    (await law(db, 1)).title = "שם אחר"
    await db.commit()
    changed = await client.get("/api/laws", headers={"If-None-Match": (await client.get("/api/laws")).headers["etag"]})
    assert changed.status_code == 304
    assert "שם אחר" in (await client.get("/api/laws")).text


async def test_says_how_many_laws_have_no_summary(feed, client, older):
    assert (await client.get("/api/coverage")).json() == {"laws": LAWS + 300, "without_summary": 300, "summaries_since_term": 25}


async def test_the_list_of_every_law_stays_small(db, client):
    """Made-up names compress differently from real ones, so the letters here are partly
    random, which is worse. The real size is in the README."""
    pick = random.Random(1)
    letters = "אבגדהוזחטיכלמנסעפצקרשת"
    for n in range(8000):
        name = " ".join([*pick.choices(WORDS, k=6), *("".join(pick.choices(letters, k=5)) for _ in range(4))])
        db.add(Decision(source=DecisionSource.knesset_law, external_id=str(n), title=f"{name}, התשפ״ד–2024", source_url="x", documents=[],
                        term=25 if n < 600 else 1 + n % 24, published_at=datetime(1949, 1, 1, tzinfo=timezone.utc) + timedelta(days=3 * n), tags=[]))
    await db.commit()
    sent = gzip.compress((await client.get("/api/laws")).content, 6)
    assert len(json.loads(gzip.decompress(sent))) == 8000 and len(sent) < 500_000, len(sent)
