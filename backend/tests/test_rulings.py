from dataclasses import replace
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import sync
from app.configuration import settings
from app.db import get_db_handler
from app.models import Basis, Decision, DecisionSource, DecisionTag, Effect, Ruling, Scope, Validity
from app.repeals import KNOWN_REPEALS
from app.rulings import KNOWN_RULINGS, KnownRuling, apply_rulings

VOID = KnownRuling(1, "1/26", date(2026, 9, 3), Effect.void, "בטל", "https://supremedecisions.court.gov.il/x",
                   reports=("https://news.test/secret",))


@pytest.fixture
async def laws(db):
    for bill in (1, 2):
        db.add(Decision(
            source=DecisionSource.knesset_law, external_id=str(bill), title=f"חוק {bill}", term=25, source_url="x",
            documents=[], published_at=datetime(2026, 1, bill, tzinfo=timezone.utc), analyzed_at=datetime.now(timezone.utc),
            tags=[DecisionTag(axis="economy", direction=1, explanation="x", quote="y")],
            validity=Validity(scope=Scope.whole, valid_until=date(2026, 11, 30), quote="עד", basis=Basis.ai) if bill == 1 else None,
        ))
    await db.commit()


async def test_a_void_law_says_so_in_the_list_and_on_its_page(client, db, laws):
    assert await apply_rulings(db, [VOID]) == []
    await db.commit()
    answer = await client.get("/api/laws")
    first, second = sorted(answer.json(), key=lambda law: law["title"])
    assert first["rulings"] == [{"case_number": "1/26", "ruled_on": "2026-09-03", "effect": "void",
                                 "source_url": VOID.source_url, "basis": "ai"}]
    assert "rulings" not in second
    page = await client.get(f"/api/laws/{first['id']}")
    assert page.json()["rulings"] == first["rulings"]
    assert "news.test" not in answer.text + page.text


async def test_the_database_says_exactly_what_the_list_says(db, laws):
    await apply_rulings(db, [VOID])
    id_ = (await db.scalars(select(Ruling))).one().id
    await apply_rulings(db, [replace(VOID, confirmed_by="site owner", confirmed_on=date(2026, 12, 27))])
    row = (await db.scalars(select(Ruling))).one()
    assert (row.id, row.basis) == (id_, Basis.person)
    await apply_rulings(db, [])
    assert (await db.scalars(select(Ruling))).all() == []


async def test_a_ruling_on_a_law_we_do_not_have_is_named_and_stops_nothing(db, laws):
    assert await apply_rulings(db, [replace(VOID, bill=99), VOID]) == [99]
    assert len((await db.scalars(select(Ruling))).all()) == 1


async def test_the_daily_check_copies_rulings_even_when_our_other_lists_do_not_fit(db, laws, monkeypatch):
    async def broken(db):
        raise RuntimeError("no")
    monkeypatch.setattr("app.rulings.KNOWN_RULINGS", (VOID, replace(VOID, bill=99)))
    monkeypatch.setattr(sync, "apply_lists", broken)
    monkeypatch.setattr("app.our_topics.WOMEN", ())
    monkeypatch.setattr("app.explanations.OLD_LAWS", ())
    run = sync._Run(get_db_handler(), None)
    await run._lists()
    assert run.warnings == ["bills in app/rulings.py that are not stored: [99]", "RuntimeError: no"]
    assert len((await db.scalars(select(Ruling))).all()) == 1


@pytest.mark.parametrize("fields", [
    {"effect": Effect.partly_void}, {"effect": Effect.postponed}, {"effect": Effect.frozen}, {"confirmed_by": "site owner"},
])
async def test_the_database_refuses_an_entry_without_what_its_effect_needs(db, laws, fields):
    with pytest.raises(IntegrityError):
        await apply_rulings(db, [replace(VOID, **fields)])


async def test_a_void_law_is_never_the_example(client, db, laws, monkeypatch):
    monkeypatch.setattr(settings, "example_bill", "2")
    assert (await client.get("/api/laws/example")).json()["title"] == "חוק 2"
    await apply_rulings(db, [replace(VOID, bill=2)])
    await db.commit()
    assert (await client.get("/api/laws/example")).json() is None


def test_the_known_rulings():
    assert {(r.bill, r.effect) for r in KNOWN_RULINGS} == {(2207472, Effect.void), (2168881, Effect.void)}
    assert all(r.source_url.startswith("https://supremedecisions.court.gov.il/") for r in KNOWN_RULINGS)
    # A court doesn't repeal.
    assert not {r.bill for r in KNOWN_RULINGS} & {r.repealed for r in KNOWN_REPEALS}
    assert len(KNOWN_REPEALS) == 4
