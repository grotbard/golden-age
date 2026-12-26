"""What the Knesset's own list says became of each law."""
from datetime import date

import httpx
import pytest
from sqlalchemy import delete

from app.db import DatabaseHandler
from app.models import Basis, Decision, OfficialStatus, Repeal, Scope, StatusRead, SyncOutcome, Validity
from app.official_status import Status, TooManyStatusesGone, status_of
from app.sync import run_statuses
from scripts.sync import import_statuses, lines

from .test_sync import LAWS, Feed, count, law, lists  # noqa: F401
from .test_sync import feed  # noqa: F401

VALID, REPEALED, EXPIRED, OUTDATED = (6079, "תקף"), (6080, "בטל"), (6081, "פקע"), (6082, "נושן")
TODAY = date(2026, 12, 26)
ORIGINALS = range(1001, 1201)


def entry(id_, status=VALID, finish=None):
    return {"Id": id_, "LawValidityID": status[0], "LawValidityDesc": status[1], "ValidityFinishDate": finish}


def binding(id_, bill, law_id, kind=6012):
    return {"Id": id_, "LawID": bill, "IsraelLawID": law_id, "BindingType": kind}


@pytest.fixture
async def listed(feed, db):  # noqa: F811
    """200 older laws with an entry each, and a covered one."""
    for n in ORIGINALS:
        db.add(Decision(source="knesset_law", external_id=str(n), title=f"חוק ישן {n}", term=10, source_url="https://x"))
    # The first run read empty lists.
    await db.execute(delete(StatusRead))
    await db.commit()
    feed.entries = {n: entry(n) for n in [*ORIGINALS, 7]}
    feed.bindings = {n: binding(n, n, n) for n in [*ORIGINALS, 7]}
    real = feed.rows
    feed.rows = lambda name, filter_: (
        list(feed.entries.values()) if name == "KNS_IsraelLaw" else list(feed.bindings.values()) if name == "KNS_LawBinding" else real(name, filter_))
    return feed


def only(feed):  # noqa: F811
    return run_statuses(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))


async def status(client, db, bill):
    return (await client.get(f"/api/laws/{(await law(db, bill)).id}")).json()["official_status"]


async def test_each_status_on_the_page_of_an_older_law(listed, client, db):
    assert await status(client, db, 1001) is None
    # Summer time that Israel didn't use on that day: midnight still stands for the day.
    listed.entries |= {1002: entry(1002, REPEALED, "1990-01-01T00:00:00+02:00"), 1003: entry(1003, EXPIRED, "1953-12-31T00:00:00+03:00"),
                       1004: entry(1004, EXPIRED), 1005: entry(1005, OUTDATED), 7: entry(7, REPEALED)}
    listed.asked.clear()
    done = await only(listed)
    assert (done["laws"], done["new"], done["gone"]) == (201, 201, 0)
    assert {asked.split(" ", 1)[0]: asked.split(" ", 1)[1] for asked in listed.asked} == {
        "KNS_IsraelLaw": "", "KNS_LawBinding": "BindingType eq 6012"}
    found = {bill: await status(client, db, bill) for bill in (1001, 1002, 1003, 1004, 1005)}
    assert [(s["status"], s["ended_on"]) for s in found.values()] == [
        ("valid", None), ("repealed", None), ("expired", "1953-12-31"), ("expired", None), ("outdated", None)]
    # Of the covered Knessets only the report says it.
    assert await status(client, db, 7) is None and await status(client, db, 8) is None
    assert [row.split(" ")[0] for row in done["only_feed_ended"]] == ["7"]
    listed_now = (await client.get("/api/laws")).json()
    assert not any("official_status" in one for one in listed_now) and len(listed_now) == LAWS + 200
    assert (await only(listed))["changed"] == 0


@pytest.mark.parametrize("rows, expected", [
    ([(VALID, None)], Status.valid), ([(VALID, date(2028, 5, 31))], Status.valid), ([(VALID, TODAY)], Status.valid),
    ([(VALID, date(2025, 7, 14))], None), ([(REPEALED, date(2027, 1, 1))], None), ([(EXPIRED, date(2027, 1, 1))], None),
    ([(EXPIRED, TODAY)], Status.expired), ([(OUTDATED, date(2030, 1, 1))], Status.outdated),
    ([(VALID, None), (VALID, None)], Status.valid), ([(VALID, None), (REPEALED, None)], None),
    ([((6083, "טרם נכנס לתוקף"), None)], None), ([((6079, "בטל"), None)], None),
])
def test_what_is_shown(rows, expected):
    found = status_of([OfficialStatus(decision_id=1, entry_id=n, status_id=s[0], words=s[1], finish_date=day)
                       for n, (s, day) in enumerate(rows)], TODAY)
    assert found.status is expected if expected else isinstance(found, str)


async def test_ours_comes_first_and_the_report_lists_the_difference(listed, client, db):
    ours = await law(db, 1001)
    db.add(Repeal(decision_id=ours.id, repealing_id=(await law(db, 9)).id, effective_on=date(2026, 1, 1), source_url="https://x", basis=Basis.ai))
    await db.commit()
    done = await only(listed)
    assert await status(client, db, 1001) is None and await status(client, db, 1002) is not None
    assert [row.split(" ")[0] for row in done["only_we_ended"]] == ["1001"] and not done["only_feed_ended"]


async def test_our_end_dates_are_only_compared(listed, client, db):
    def temporary(bill, until, scope=Scope.whole):
        return Validity(decision_id=bill.id, scope=scope, valid_until=until, quote="עד", basis=Basis.ai)
    listed.entries |= {n: entry(n, EXPIRED, "2024-07-27T00:00:00+03:00") for n in (1, 2, 3)} | {4: entry(4), 5: entry(5, VALID, "2024-07-27T00:00:00+03:00")}
    listed.bindings |= {n: binding(n, n, n) for n in range(1, 6)}
    same = date(2024, 7, 27)
    db.add_all([temporary(await law(db, 1), same), temporary(await law(db, 2), date(2024, 8, 1)),
                temporary(await law(db, 3), same, Scope.part), temporary(await law(db, 4), same)])
    await db.commit()
    before = (await client.get("/api/laws")).content
    done = await only(listed)
    numbers = {key: [row.split(" ")[0] for row in done[key]] for key in ("not_shown", "only_feed_ended", "only_we_ended", "other_day")}
    assert numbers == {"not_shown": ["5"], "only_feed_ended": ["3", "5"], "only_we_ended": ["4"], "other_day": ["2"]}
    assert (await client.get("/api/laws")).content == before


async def test_too_many_gone_from_either_list(listed, client, db):
    await only(listed)
    for rows in (listed.entries, listed.bindings):
        kept = dict(rows)
        for n in range(1001, 1004):
            del rows[n]
        with pytest.raises(TooManyStatusesGone):
            await only(listed)
        rows |= kept
    assert await count(db, OfficialStatus) == 201 and await count(db, StatusRead) == 1
    del listed.entries[1001], listed.bindings[1002]
    assert (await only(listed))["gone"] == 2
    assert await status(client, db, 1001) is None and await status(client, db, 1002) is None


async def test_the_daily_run_reads_them_once_a_week_and_survives_a_failure(listed, client, db, capsys, monkeypatch):
    listed.down = {"KNS_LawBinding": 500}
    run = await listed.sync()
    assert run.outcome is SyncOutcome.success and "failed" in run.report["statuses"]
    assert "FAILED. The last ones stay" in "\n".join(lines(run))
    listed.down = {}
    run = await listed.sync()
    assert run.report["statuses"]["laws"] == 201 and "201 laws with a status" in "\n".join(lines(run))
    assert not (await listed.sync()).report["statuses"] and not any("LawBinding" in asked for asked in listed.asked)
    assert await count(db, StatusRead) == 1

    # The command fails aloud, and what was there stays.
    async def fails():
        raise TooManyStatusesGone("half of them")
    async def stay(_):
        """The test's own database is still needed."""
    monkeypatch.setattr(DatabaseHandler, "dispose", stay)
    monkeypatch.setattr("scripts.sync.run_statuses", fails)
    assert await import_statuses() == 1 and "FAILED, and nothing was saved" in capsys.readouterr().out
