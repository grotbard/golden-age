"""The Knesset's subjects of laws, and the topics they become."""
import httpx
import pytest
from sqlalchemy import delete

from app.db import DatabaseHandler
from app.domains import GROUPS, NO_GROUP, Domain, topics
from app.models import Basis, Decision, DecisionDomain, DecisionSubject, SubjectRead, SyncOutcome
from app.subjects import TooManySubjectsGone
from app.sync import run_subjects
from scripts.sync import import_subjects, lines

from .test_sync import count, feed, law, lists  # noqa: F401

SETS, DIRECT, PASSING = (6012, 6010), (6013, 6010), (6013, 6011)


@pytest.fixture
async def listed(feed, db):  # noqa: F811
    """200 older laws, each setting a law about taxes."""
    for n in range(1001, 1201):
        db.add(Decision(source="knesset_law", external_id=str(n), title=f"חוק ישן {n}", term=10, source_url="https://x"))
    # The first run read empty lists.
    await db.execute(delete(SubjectRead))
    await db.commit()
    feed.subjects = [(n, "מיסוי") for n in range(1001, 1201)]
    feed.bindings = [(n, n, SETS) for n in range(1001, 1201)]
    real = feed.rows

    def rows(name, filter_):
        if name == "KNS_IsraelLawClassificiation":
            return [{"Id": i, "IsraelLawID": of, "ClassificiationDesc": subject} for i, (of, subject) in enumerate(feed.subjects)]
        if name == "KNS_LawBinding":
            return [{"Id": i, "LawID": bill, "IsraelLawID": of, "BindingType": kind[0], "AmendmentType": kind[1]}
                    for i, (bill, of, kind) in enumerate(feed.bindings)]
        return real(name, filter_)
    feed.rows = rows
    return feed


def only(feed):  # noqa: F811
    return run_subjects(httpx.AsyncClient(transport=httpx.MockTransport(feed.answer)))


async def about(client, db, bill):
    id_ = (await law(db, bill)).id
    page = (await client.get(f"/api/laws/{id_}")).json()
    row = next(one for one in (await client.get("/api/laws")).json() if one["id"] == id_)
    # The list leaves out what is empty.
    assert (row.get("domains", []), row.get("domains_by")) == (page["domains"], page["domains_by"])
    return page["domains"], page["domains_by"]


def test_the_grouping():
    grouped = [subject for subjects in GROUPS.values() for subject in subjects]
    assert GROUPS.keys() == set(Domain) and len(set(grouped)) == len(grouped) == 37
    assert len(NO_GROUP) == 14 and not NO_GROUP & set(grouped)
    assert topics(["מצב חירום", "ביטחון", "מיסוי", "דתות"]) == [Domain.finance, Domain.security]
    assert topics(["דתות"]) == topics(["מיסוי", "רווחה", "בריאות", "חינוך"]) == []


async def test_from_the_law_it_sets_or_amends_directly(listed, client, db):
    listed.subjects += [(1, "רווחה"), (1, "דתות"), (2, "בריאות"), (3, "ביטחון"), (4, "נושא חדש"), (4, "מילווה  למדינה"),
                        *((5, s) for s in ("מיסוי", "רווחה", "בריאות", "חינוך"))]
    listed.bindings += [(1, 1, SETS), (2, 1, DIRECT), (2, 2, DIRECT), (2, 3, PASSING), (3, 3, PASSING), (4, 4, DIRECT), (5, 5, DIRECT), (999999, 1, SETS)]
    done = await only(listed)
    assert await about(client, db, 1) == (["social"], "knesset")
    assert await about(client, db, 2) == (["social", "health"], "knesset")
    assert await about(client, db, 3) == ([], None)
    assert await about(client, db, 4) == (["finance"], "knesset")
    assert await about(client, db, 5) == ([], None)
    assert await about(client, db, 1001) == (["finance"], "knesset")
    assert (done["laws"], done["unknown"], done["too_many"]) == (203, ["נושא חדש"], [5])
    again = await only(listed)
    assert (again["new"], again["gone"]) == (0, 0)
    # A person's come first, AI's last.
    for bill, basis in ((1, Basis.person), (2, Basis.ai), (3, Basis.ai)):
        db.add(DecisionDomain(decision_id=(await law(db, bill)).id, domain=Domain.interior, basis=basis))
    await db.commit()
    db.expire_all()
    assert [await about(client, db, bill) for bill in (1, 2, 3)] == [
        (["interior"], "person"), (["social", "health"], "knesset"), (["interior"], "ai")]


async def test_too_many_gone_changes_nothing(listed, db):
    await only(listed)
    whole = listed.subjects
    listed.subjects = whole[3:]
    with pytest.raises(TooManySubjectsGone):
        await only(listed)
    assert await count(db, DecisionSubject) == 200 and await count(db, SubjectRead) == 1
    listed.subjects = whole[2:]
    assert (await only(listed))["gone"] == 2 and await count(db, DecisionSubject) == 198


async def test_the_daily_run_reads_them_once_a_week_and_survives_a_failure(listed, db, capsys, monkeypatch):
    listed.down = {"KNS_LawBinding": 500}
    run = await listed.sync()
    assert run.outcome is SyncOutcome.success and "failed" in run.report["subjects"]
    assert "FAILED. The tags stay" in "\n".join(lines(run))
    listed.down = {}
    run = await listed.sync()
    assert run.report["subjects"]["laws"] == 200 and "200 laws with a topic" in "\n".join(lines(run))
    assert not (await listed.sync()).report["subjects"] and await count(db, SubjectRead) == 1

    async def fails():
        raise TooManySubjectsGone("half of them")

    async def stay(_):
        """The test's own database is still needed."""
    monkeypatch.setattr(DatabaseHandler, "dispose", stay)
    monkeypatch.setattr("scripts.sync.run_subjects", fails)
    assert await import_subjects() == 1 and "FAILED, and nothing was saved" in capsys.readouterr().out
