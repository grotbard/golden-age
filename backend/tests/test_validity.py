from dataclasses import replace
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.configuration import settings
from app.models import Decision, DecisionSource, DecisionTag, Repeal, Scope, Validity
from app.repeals import KnownRepeal, apply_repeals
from app.validity import (
    InvalidValidity, KnownValidity, apply_validity, check_validity, dates_in, fingerprint,
    may_be_temporary,
)

# Made-up laws. The third and fourth extend the first.
SUMMARIES = {
    1: "החוק נקבע כהוראת שעה עד ליום ה-31 במרץ 2024.",
    2: "החוק מקים רשות. הפטור ממס יחול עד 31.12.2025.",
    3: "תוקפו של חוק הניסוי הוארך עד סוף שנת 2025.",
    4: "תוקפו של חוק הניסוי הוארך בשנתיים נוספות.",
    5: "החוק מקים מועצה.",
}
FIRST = KnownValidity(1, Scope.whole, fingerprint(SUMMARIES[1]), date(2024, 3, 31), "עד ליום ה-31 במרץ 2024")
PART = KnownValidity(2, Scope.part, fingerprint(SUMMARIES[2]), date(2025, 12, 31), "יחול עד 31.12.2025")
EXTENDS = KnownValidity(
    3, Scope.whole, fingerprint(SUMMARIES[3]), date(2025, 12, 31), "עד סוף שנת 2025",
    extends=1, extends_quote="חוק הניסוי",
)
UNDATED = KnownValidity(
    4, Scope.whole, fingerprint(SUMMARIES[4]), None, "בשנתיים נוספות", extends=3, extends_quote="חוק הניסוי"
)
NOTHING = KnownValidity(5, Scope.none, fingerprint(SUMMARIES[5]))
BY_PERSON = {"confirmed_by": "site owner", "confirmed_on": date(2026, 12, 26)}


@pytest.fixture
async def laws(db):
    db.add_all(
        Decision(
            source=DecisionSource.knesset_law, external_id=str(bill), title=f"חוק {bill}", term=25,
            source_url="x", documents=[], official_summary=summary,
            published_at=datetime(2024, bill, 1, tzinfo=timezone.utc),
            analyzed_at=datetime.now(timezone.utc),
            tags=[DecisionTag(axis="economy", direction=1, explanation="x", quote="y")],
        )
        for bill, summary in SUMMARIES.items()
    )
    await db.commit()


async def shown(client) -> dict[str, dict | None]:
    return {i["title"][-1]: i["validity"] for i in (await client.get("/api/laws")).json()}


@pytest.mark.parametrize("text,expected", [
    ("עד 31.12.2025", date(2025, 12, 31)),
    ("עד 15/08/2023", date(2023, 8, 15)),
    ("עד 7.11.24.", date(2024, 11, 7)),
    ("עד ליום ט\"ו בניסן (31 במרץ 2026)", date(2026, 3, 31)),
    ("עד ה-15 בפברואר 2028", date(2028, 2, 15)),
    ("עד תום שנת 2026", date(2026, 12, 31)),
    ("עד לסוף 2026", date(2026, 12, 31)),
    ("עד 30בינואר 2024", date(2024, 1, 30)),  # written so in one real summary
])
def test_reads_every_form_of_a_date(text, expected):
    assert dates_in(text) == {expected}


@pytest.mark.parametrize("text", ["לשנתיים", "31.2.2025", "בשנת 2025", "סעיף 12.5", "31.12.20251"])
def test_never_makes_up_a_date(text):
    assert dates_in(text) == set()


async def test_shows_only_known_dates(client, db, laws):
    result = await apply_validity(db, [FIRST, PART, replace(UNDATED, extends=None, extends_quote=None), NOTHING])
    await db.commit()
    law = await shown(client)
    assert law["1"] == {"scope": "whole", "valid_until": "2024-03-31", "basis": "ai", "extended_by": None, "extended_until": None}
    assert law["2"]["scope"] == "part"
    assert law["3"] is law["4"] is law["5"] is None
    assert result.undated == 1
    assert result.to_read == {3: "not read yet"}


async def test_the_date_shown_is_that_of_the_last_law_in_the_chain(client, db, laws):
    await apply_validity(db, [FIRST, EXTENDS])
    await db.commit()
    law = await shown(client)
    assert (law["1"]["extended_by"]["title"], law["1"]["extended_until"]) == ("חוק 3", "2025-12-31")
    assert law["3"]["extended_by"] is None

    # The last one states no date: it is linked, and no date is worked out.
    await apply_validity(db, [FIRST, EXTENDS, UNDATED])
    await db.commit()
    db.expire_all()
    law = await shown(client)
    assert (law["1"]["extended_by"]["title"], law["1"]["extended_until"]) == ("חוק 4", None)
    assert law["1"]["valid_until"] == "2024-03-31"


async def test_an_extension_can_date_a_law_whose_own_summary_does_not(client, db, laws):
    await apply_validity(db, [replace(FIRST, valid_until=None), EXTENDS])
    await db.commit()
    law = await shown(client)
    assert (law["1"]["valid_until"], law["1"]["extended_until"]) == (None, "2025-12-31")


async def test_an_extension_by_a_repealed_law_goes_to_review(client, db, laws):
    await apply_repeals(db, [KnownRepeal(3, 5, date(2026, 1, 1), "x")])
    result = await apply_validity(db, [FIRST, EXTENDS])
    await db.commit()
    assert (await shown(client))["1"]["extended_by"] is None
    assert result.to_read[1] == "extended by bill 3, which was repealed"


async def test_a_notice_is_confirmed_only_when_all_of_it_is(client, db, laws):
    first = replace(FIRST, **BY_PERSON)
    await apply_validity(db, [first, EXTENDS])
    await db.commit()
    assert (await shown(client))["1"]["basis"] == "ai"
    await apply_validity(db, [first, replace(EXTENDS, **BY_PERSON)])
    await db.commit()
    db.expire_all()
    assert (await shown(client))["1"]["basis"] == "person"


@pytest.mark.parametrize("entry,problem", [
    (replace(FIRST, quote="עד ליום 31 במרץ 2024"), "not in the summary"),
    (replace(FIRST, valid_until=date(2024, 4, 1)), "is not in the quote"),
    (replace(FIRST, quote=None), "a date needs a quote"),
    (replace(FIRST, quote=None, valid_until=None), "the title doesn't say"),
    (replace(FIRST, scope=Scope.none), "nothing ends"),
    (replace(FIRST, unclear="two dates"), "can't have a date"),
    (replace(FIRST, confirmed_by="site owner"), "both a role and a day"),
    (replace(FIRST, bill=99), "bill 99 is not stored"),
    (replace(EXTENDS, extends_quote="חוק אחר"), "not in the summary"),
    (replace(EXTENDS, extends_quote=None), "the words that name it"),
    (EXTENDS, "not listed as temporary"),
])
async def test_any_wrong_entry_stops_the_import(db, laws, entry, problem):
    with pytest.raises(InvalidValidity, match=problem):
        await apply_validity(db, [entry])
    assert (await db.scalars(select(Validity))).all() == []


async def test_impossible_extensions_stop_the_import(db, laws):
    back = replace(FIRST, extends=3, extends_quote="החוק")
    with pytest.raises(InvalidValidity, match="not an earlier law"):
        await apply_validity(db, [back, replace(EXTENDS, extends=None, extends_quote=None)])
    late = replace(FIRST, valid_until=None)
    with pytest.raises(InvalidValidity, match="listed twice"):
        await apply_validity(db, [late, late])


async def test_a_changed_summary_goes_back_to_the_list(client, db, laws):
    known = [replace(FIRST, **BY_PERSON), PART]
    await apply_validity(db, known)
    law = await db.scalar(select(Decision).where(Decision.external_id == "1"))
    # The quote still stands: it is shown, but no longer as confirmed.
    law.official_summary += " תיקון."
    result = await apply_validity(db, known)
    await db.commit()
    assert result.to_read[1] == "the summary changed"
    assert (await shown(client))["1"]["basis"] == "ai"

    # The quote is gone: so is the date. The import goes on.
    law.official_summary = "נוסח אחר."
    assert (await apply_validity(db, known)).to_read[1] == "the summary changed"
    await db.commit()
    db.expire_all()
    assert (await shown(client))["1"] is None


async def test_a_contradiction_is_temporary_without_a_date_and_waits_for_a_person(client, db, laws):
    entry = replace(FIRST, valid_until=None, unclear="the two dates differ")
    result = await apply_validity(db, [entry])
    await db.commit()
    assert result.to_read[1] == "the two dates differ"
    assert result.undated == 1
    assert (await shown(client))["1"] is None


async def test_checking_writes_nothing_and_a_removed_entry_removes_its_row(db, laws):
    await check_validity(db, [FIRST])
    assert (await db.scalars(select(Validity))).all() == []
    await apply_validity(db, [FIRST])
    await apply_validity(db, [])
    assert (await db.scalars(select(Validity))).all() == []


@pytest.mark.parametrize("entry", [FIRST, PART, replace(FIRST, valid_until=None)])
async def test_a_temporary_law_is_never_the_example(client, db, laws, monkeypatch, entry):
    monkeypatch.setattr(settings, "example_bill", str(entry.bill))
    assert (await client.get("/api/laws/example")).json() is not None
    await apply_validity(db, [entry])
    await db.commit()
    assert (await client.get("/api/laws/example")).json() is None


@pytest.mark.parametrize("title,summary,expected", [
    ("חוק הניסוי (הוראת שעה)", None, True),
    ("חוק", "החוק יעמוד בתוקף עד 1.1.2027.", True),
    ("חוק", "ההסדר יחול לתקופה של חמש שנים.", True),
    ("חוק", "החוק מקים מועצה.", False),
])
def test_the_search_only_lists_laws_to_read(title, summary, expected):
    assert may_be_temporary(title, summary) is expected


async def test_a_repealed_law_keeps_its_official_words_for_the_repealing_row(client, db, laws):
    law = await db.scalar(select(Decision).where(Decision.external_id == "1"))
    law.plain_summary = "בקיצור"
    db.add(Repeal(decision_id=law.id, repealing_id=5, effective_on=date(2026, 1, 1), source_url="x", basis="ai"))
    await db.commit()
    texts = (await client.get("/api/laws/summaries")).json()
    assert texts[str(law.id)] == {"plain": "בקיצור", "official": SUMMARIES[1]}
