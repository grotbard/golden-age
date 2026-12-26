from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select

from app import knesset, repeals
from app.configuration import settings
from app.models import Decision, DecisionSource, DecisionTag, Repeal, RepealReview
from app.repeals import KNOWN_REPEALS, InvalidRepeal, KnownRepeal, apply_repeals, queue_reviews

KNOWN = KnownRepeal(repealed=1, repealing=2, effective_on=date(2026, 7, 28), source_url="https://law.test/2.pdf")


def law(bill, title="חוק", term=25, day=1, analysed=False):
    tags = [DecisionTag(axis="economy", direction=1, explanation="x", quote="y")] if analysed else []
    return Decision(
        source=DecisionSource.knesset_law, external_id=str(bill), title=title, term=term, source_url="x",
        documents=[], published_at=datetime(2026, 12, day, tzinfo=timezone.utc), tags=tags,
        analyzed_at=datetime.now(timezone.utc) if analysed else None,
    )


@pytest.fixture
def laws(db):
    db.add_all([
        law(1, "חוק התקשורת", analysed=True),
        law(2, "חוק התקשורת (ביטול)", term=26, day=20),
        law(3, "חוק פיצוי בשל ביטול טיסה"),
        law(4, "חוק חדש", term=26),
        law(5, "חוק אחר"),
    ])


async def test_both_laws_link_to_each_other(client, db, laws):
    await db.commit()
    await apply_repeals(db, [KNOWN])
    await db.commit()

    items = {i["title"]: i for i in (await client.get("/api/laws")).json()}
    assert len(items) == 5  # both Knessets
    old, new = items["חוק התקשורת"], items["חוק התקשורת (ביטול)"]
    assert "repeal" not in new and new["term"] == 26
    assert old["repeal"]["effective_on"] == "2026-07-28"
    assert old["repeal"]["basis"] == "ai"
    assert old["repeal"]["repealing"]["id"] == new["id"]
    assert old["repeal"]["repealing"]["published_at"].startswith("2026-12-20")

    assert [r["decision"]["title"] for r in new["repeals"]] == ["חוק התקשורת"]
    assert "repeals" not in old

    detail = (await client.get(f"/api/laws/{new['id']}")).json()
    assert [r["decision"]["id"] for r in detail["repeals"]] == [old["id"]]
    assert (await client.get(f"/api/laws/{old['id']}")).json()["repeal"] == old["repeal"]


async def test_applying_twice_changes_nothing_and_a_removed_line_removes_the_notice(db, laws):
    await db.commit()
    await apply_repeals(db, [KNOWN])
    first = (await db.scalars(select(Repeal))).one().id
    await apply_repeals(db, [KNOWN])
    assert (await db.scalars(select(Repeal))).one().id == first
    await apply_repeals(db, [])
    assert await db.scalar(select(func.count()).select_from(Repeal)) == 0


async def test_an_unknown_bill_or_a_future_repeal_fails(db, laws):
    await db.commit()
    with pytest.raises(InvalidRepeal, match="99"):
        await apply_repeals(db, [KnownRepeal(1, 99, KNOWN.effective_on, "x")])
    with pytest.raises(InvalidRepeal, match="does not apply yet"):
        await apply_repeals(db, [KnownRepeal(1, 2, date.today() + timedelta(days=1), "x")])


async def test_a_title_only_queues_a_law(client, db, laws, monkeypatch):
    await db.commit()
    assert await queue_reviews(db) == 3
    assert await queue_reviews(db) == 3
    await db.commit()
    reasons = dict((await db.execute(
        select(Decision.external_id, RepealReview.reason).join(RepealReview, RepealReview.decision_id == Decision.id)
    )).tuples().all())
    assert reasons == {"2": "title", "3": "title", "4": "new Knesset"}
    assert not any("repeal" in i for i in (await client.get("/api/laws")).json())

    # Read by AI: still waits. Read by a person: done.
    await apply_repeals(db, [KNOWN])
    assert await queue_reviews(db) == 3
    await apply_repeals(db, [KnownRepeal(1, 2, KNOWN.effective_on, "x", confirmed_by="site owner",
                                         confirmed_on=date(2026, 12, 26))])
    assert (await db.scalars(select(Repeal))).one().basis == "person"
    assert await queue_reviews(db) == 2
    monkeypatch.setitem(repeals.REVIEWED_WITHOUT_REPEAL, 3, "flight cancellations")
    assert await queue_reviews(db) == 1


async def test_a_repealed_law_is_never_the_example(client, db, laws, monkeypatch):
    monkeypatch.setattr(settings, "example_bill", "1")
    await db.commit()
    assert (await client.get("/api/laws/example")).json()["title"] == "חוק התקשורת"
    await apply_repeals(db, [KNOWN])
    await db.commit()
    assert (await client.get("/api/laws/example")).json() is None


async def test_the_import_reads_every_knesset_and_saves_all_or_nothing(db, monkeypatch):
    def bill(id_, name, term):
        return {"Id": id_, "KnessetNum": term, "Name": name, "PublicationDate": "2026-12-13T00:00:00+02:00",
                knesset.DOCUMENTS: [], f"{knesset.DOCUMENTS}@odata.count": 0}

    asked = []

    def answer(request):
        asked.append(request.url.params["$filter"])
        rows = [bill(1, "חוק התקשורת", 25), bill(2, "חוק התקשורת (ביטול)", 26)]
        return httpx.Response(200, json={"value": rows, "@odata.count": 2})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        with pytest.raises(InvalidRepeal):  # the real list names bills this feed lacks
            await knesset.import_laws(db, client)
        await db.rollback()
        assert await db.scalar(select(func.count()).select_from(Decision)) == 0

        monkeypatch.setattr(repeals, "KNOWN_REPEALS", (KNOWN,))
        monkeypatch.setattr("app.validity.KNOWN_VALIDITY", ())
        monkeypatch.setattr("app.validity.KNOWN_OUTCOMES", ())
        result = await knesset.import_laws(db, client)
    assert (len(result.laws.new), len(result.laws.changed), result.to_review) == (2, 0, 1)
    assert "KnessetNum ge 25" in asked[0]


def test_the_known_repeals():
    assert {(r.repealed, r.repealing) for r in KNOWN_REPEALS} == {
        (2201200, 2245672), (2201202, 2245641), (2197909, 2245597), (1042100, 2245767),
    }
    assert all(bool(r.confirmed_by) == bool(r.confirmed_on) for r in KNOWN_REPEALS)


async def test_what_a_repeal_rests_on(client, db, laws):
    reports = ("https://news.test/1",)
    checked = replace(KNOWN, reports=reports)
    await db.commit()
    for known, basis in ((KNOWN, "ai"), (checked, "ai_checked"),
                         (replace(checked, confirmed_by="site owner", confirmed_on=date(2026, 12, 26)), "person")):
        await apply_repeals(db, [known])
        await db.commit()
        body = await client.get("/api/laws")
        assert f'"basis":"{basis}"' in body.text and "news.test" not in body.text
    # AI's check is not a person's, so the law still waits for one.
    await apply_repeals(db, [checked])
    waiting = await queue_reviews(db)
    await apply_repeals(db, [KNOWN])
    assert await queue_reviews(db) == waiting


def test_the_known_repeals_were_checked_by_ai_and_by_no_person():
    from app.repeals import KNOWN_REPEALS
    assert {k.repealed for k in KNOWN_REPEALS if k.basis == "ai_checked"} >= {2201200, 2201202, 2197909, 1042100}
    assert not [k for k in KNOWN_REPEALS if k.confirmed_by]
