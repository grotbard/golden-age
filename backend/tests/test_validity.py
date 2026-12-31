from dataclasses import replace
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.configuration import settings
from app.known_validity import KNOWN_OUTCOMES, KNOWN_VALIDITY, Extends, KnownOutcome, KnownValidity
from app.models import Decision, DecisionSource, DecisionTag, Repeal, Scope, Step, Validity
from app.repeals import KnownRepeal, apply_repeals
from app.validity import (
    GONE, InvalidValidity, apply_validity, check_validity, dates_in, fingerprint,
    may_be_temporary, stop_quoting,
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
    extends=(Extends("חוק הניסוי", 1),),
)
UNDATED = KnownValidity(
    4, Scope.whole, fingerprint(SUMMARIES[4]), None, "בשנתיים נוספות", extends=(Extends("חוק הניסוי", 3),)
)
EXTENDS_ALONE = replace(EXTENDS, extends=())
LAW_URL = "https://fs.knesset.gov.il/25/law/x.pdf"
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
    return {i["title"][-1]: i.get("validity") for i in (await client.get("/api/laws")).json()}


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


async def test_shows_every_temporary_law_and_nothing_else(client, db, laws):
    result = await apply_validity(db, [FIRST, PART, replace(UNDATED, extends=()), NOTHING])
    await db.commit()
    law = await shown(client)
    assert law["1"] == {"scope": "whole", "valid_until": "2024-03-31", "at_latest": False, "source": "summary", "law_url": None, "basis": "ai", "summary_changed": False,
                        "extended_by": None, "extended_until": None,
                        "followed_by": None, "outcome": None, "followed_until": None, "followed_at_latest": False,
                        "next_id": None, "next_step": None}
    assert law["2"]["scope"] == "part"
    assert (law["4"]["scope"], law["4"]["valid_until"]) == ("whole", None)
    assert law["3"] is law["5"] is None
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


async def test_a_law_that_waits_for_its_publication_can_extend_an_earlier_one(client, db, laws):
    law = await db.scalar(select(Decision).where(Decision.external_id == "3"))
    law.published_at = None
    await db.commit()
    await apply_validity(db, [FIRST, EXTENDS])
    await db.commit()
    assert (await shown(client))["1"]["extended_by"]["title"] == "חוק 3"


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
    # The next law is still known, so the chain can be counted as repealed.
    ids = {i["title"][-1]: i["id"] for i in (await client.get("/api/laws")).json()}
    first = (await shown(client))["1"]
    assert (first["next_id"], first["next_step"]) == (ids["3"], "extended")


async def test_a_repealed_law_in_the_middle_of_a_chain_goes_to_review(db, laws):
    await apply_repeals(db, [KnownRepeal(1, 5, date(2026, 1, 1), "x")])
    assert (await check_validity(db, [FIRST, EXTENDS])).to_read[1] == "repealed, yet bill 3 came after it"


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
    (replace(FIRST, law_url="https://example.com/x.pdf"), "its address at the Knesset"),
    (replace(FIRST, law_url=LAW_URL, valid_until=date(2025, 1, 1)), "is not in the quote"),
    (replace(FIRST, valid_until=None, at_latest=True), "needs a date"),
    (replace(FIRST, confirmed_by="site owner"), "both a role and a day"),
    (replace(FIRST, bill=99), "bill 99 is not stored"),
    (replace(EXTENDS, extends=(Extends("חוק אחר", 1),)), "not in the summary"),
    (replace(EXTENDS, extends=(Extends("חוק הניסוי"),)), "why it isn't linked"),
    (replace(EXTENDS, extends=(Extends("חוק הניסוי", 1, until=date(2026, 1, 1)),)), "is not in the quote"),
    (EXTENDS, "not listed as temporary"),
])
async def test_any_wrong_entry_stops_the_import(db, laws, entry, problem):
    with pytest.raises(InvalidValidity, match=problem):
        await apply_validity(db, [entry])
    assert (await db.scalars(select(Validity))).all() == []


async def test_impossible_extensions_stop_the_import(db, laws):
    back = replace(FIRST, extends=(Extends("החוק", 3),))
    with pytest.raises(InvalidValidity, match="not an earlier law"):
        await apply_validity(db, [back, replace(EXTENDS, extends=())])
    late = replace(FIRST, valid_until=None)
    with pytest.raises(InvalidValidity, match="listed twice"):
        await apply_validity(db, [late, late])


async def change(db, bill: int, summary: str) -> Decision:
    law = await db.scalar(select(Decision).where(Decision.external_id == str(bill)))
    law.official_summary = summary
    await db.flush()
    return law


async def page(client, title: str) -> dict:
    ids = {i["title"]: i["id"] for i in (await client.get("/api/laws")).json()}
    return (await client.get(f"/api/laws/{ids[title]}")).json()["validity"]


async def test_a_changed_summary_with_the_same_quote_changes_nothing(client, db, laws):
    known = [replace(FIRST, **BY_PERSON)]
    await apply_validity(db, known)
    await db.commit()
    before = (await shown(client))["1"]
    await change(db, 1, SUMMARIES[1] + " תיקון.")
    result = await apply_validity(db, known)
    await db.commit()
    assert (await shown(client))["1"] == before and before["basis"] == "person"
    assert 1 not in result.to_read and not result.other_ends


async def test_a_law_whose_quote_is_gone_keeps_its_end_and_its_place(client, db, laws):
    known = [replace(e, **BY_PERSON) for e in (FIRST, EXTENDS, UNDATED)]
    await apply_validity(db, known)
    await db.commit()
    before = await shown(client)
    await change(db, 3, "נוסח אחר.")
    result = await apply_validity(db, known)
    await db.commit()
    db.expire_all()
    after = await shown(client)
    waiting = {"summary_changed": True, "basis": "ai"}
    assert after["3"] == before["3"] | waiting, "only not confirmed any more"
    # The laws around it say the same; what rests on it isn't confirmed either.
    assert after["1"] == before["1"] | {"basis": "ai"} and after["4"] == before["4"]
    assert (await page(client, "חוק 3"))["quote"] is None
    assert result.to_read[3] == GONE and not result.other_ends

    # Someone read it again.
    await apply_validity(db, [known[0], replace(known[1], summary=fingerprint("נוסח אחר."), quote=None, valid_until=None,
                                                law_url=None, scope=Scope.none, extends=())])
    await db.commit()
    db.expire_all()
    assert (await shown(client))["3"] is None


@pytest.mark.parametrize("summary,found", [
    ("תוקפו של חוק הניסוי הוארך עד 30.6.2027.", [date(2027, 6, 30)]),
    ("תוקף החוק הוארך עד תום 2025, ולא עד 30.6.2027.", None),  # ours is still there
    ("החוק התקבל ב־30.6.2027. " + "מילים " * 30 + "הוארך.", None),  # not near
    ("החוק הוארך.", None),
])
async def test_another_end_in_a_changed_summary_is_only_reported(client, db, laws, summary, found):
    await change(db, 3, summary)
    result = await apply_validity(db, [FIRST, EXTENDS])
    await db.commit()
    assert result.other_ends == ({3: (date(2025, 12, 31), found)} if found else {})
    law = await shown(client)
    assert (law["3"]["valid_until"], law["1"]["extended_until"]) == ("2025-12-31", "2025-12-31")


async def test_a_gone_quote_of_an_extension_keeps_the_link(client, db, laws):
    law = await change(db, 3, "הוארך תוקף חוק הניסוי. הכול עד סוף שנת 2025.")
    entry = replace(EXTENDS, summary=fingerprint(law.official_summary), extends=(Extends("הוארך תוקף חוק הניסוי", 1),), **BY_PERSON)
    known = [replace(FIRST, **BY_PERSON), entry]
    await apply_validity(db, known)
    await db.commit()
    before = await shown(client)
    await change(db, 3, "הכול עד סוף שנת 2025.")
    result = await apply_validity(db, known)
    await db.commit()
    db.expire_all()
    after = await shown(client)
    assert after["1"] == before["1"] | {"basis": "ai"} and after["1"]["extended_by"]
    # Its own end is still quoted, so its notice doesn't speak of an older summary.
    assert after["3"]["summary_changed"] is False
    assert result.to_read[3] == GONE


async def test_an_end_from_the_law_or_the_title_does_not_change(client, db, laws):
    titled = await change(db, 5, SUMMARIES[5])
    titled.title = "חוק (הוראת שעה) 5"
    known = [replace(FIRST, law_url=LAW_URL, quote="עד 31.3.2024", **BY_PERSON), KnownValidity(5, Scope.whole, fingerprint(SUMMARIES[5]), **BY_PERSON)]
    await apply_validity(db, known)
    await db.commit()
    before = await shown(client)
    await change(db, 1, "נוסח אחר.")
    await change(db, 5, "נוסח אחר.")
    result = await apply_validity(db, known)
    await db.commit()
    assert await shown(client) == before
    # There is no quote to look for, so a person has to.
    assert result.to_read[1] == result.to_read[5] == "the summary changed"


async def test_old_words_go_even_when_the_lists_cant_be_copied(client, db, laws):
    await apply_validity(db, [replace(FIRST, **BY_PERSON)])
    await change(db, 1, "נוסח אחר.")
    await stop_quoting(db)
    await db.commit()
    said = await page(client, "חוק 1")
    assert (said["quote"], said["summary_changed"], said["basis"], said["valid_until"]) == (None, True, "ai", "2024-03-31")


async def test_a_disputed_entry_is_shown_and_waits_for_a_person(client, db, laws):
    entry = replace(FIRST, disputed=True)
    result = await apply_validity(db, [entry])
    await db.commit()
    assert result.to_read[1] == "the two readings differed"
    assert (await shown(client))["1"]["basis"] == "ai"
    assert 1 not in (await check_validity(db, [replace(entry, **BY_PERSON)])).to_read


async def test_an_entry_can_come_from_the_published_law(client, db, laws):
    # Its words are not in the summary; the extension's still have to be.
    entry = replace(EXTENDS, quote="ועד יום 31 ביולי 2026", valid_until=date(2026, 7, 31), law_url=LAW_URL)
    await apply_validity(db, [FIRST, entry])
    await db.commit()
    law = await shown(client)
    assert (law["3"]["source"], law["3"]["law_url"]) == ("law", LAW_URL)
    assert (law["1"]["source"], law["1"]["extended_until"]) == ("summary", "2026-07-31")


async def test_the_quote_comes_with_the_law_page_only(client, db, laws):
    law = await db.scalar(select(Decision).where(Decision.external_id == "5"))
    law.title = "חוק (הוראת שעה) 5"
    await apply_validity(db, [FIRST, KnownValidity(5, Scope.whole, fingerprint(SUMMARIES[5]))])
    await db.commit()
    assert "quote" not in (await shown(client))["1"]
    ids = {i["title"][-1]: i["id"] for i in (await client.get("/api/laws")).json()}
    first, titled = [(await client.get(f"/api/laws/{ids[n]}")).json()["validity"] for n in "15"]
    assert (first["source"], first["quote"]) == ("summary", FIRST.quote)
    assert (titled["source"], titled["quote"], titled["valid_until"]) == ("title", None, None)


async def test_one_law_can_extend_two_to_different_days(client, db, laws):
    law = await db.scalar(select(Decision).where(Decision.external_id == "4"))
    law.official_summary = "האחד הוארך עד 31.1.2027. השני הוארך עד 31.7.2027."
    both = KnownValidity(4, Scope.part, fingerprint(law.official_summary), date(2027, 7, 31), "השני הוארך עד 31.7.2027", extends=(
        Extends("האחד הוארך עד 31.1.2027", 1, until=date(2027, 1, 31)), Extends("השני הוארך", 2)))
    await apply_validity(db, [FIRST, PART, both])
    await db.commit()
    law = await shown(client)
    assert (law["1"]["extended_until"], law["2"]["extended_until"]) == ("2027-01-31", "2027-07-31")


# The fifth law made the arrangement permanent, though nothing in it ends.
KEPT = KnownOutcome(5, 3, Step.permanent, "החוק מקים מועצה")


async def test_every_law_of_a_chain_leads_to_its_last_step(client, db, laws):
    await apply_validity(db, [FIRST, EXTENDS, NOTHING], [KEPT])
    await db.commit()
    law = await shown(client)
    for n in "13":
        assert (law[n]["followed_by"]["title"], law[n]["outcome"], law[n]["followed_until"]) == ("חוק 5", "permanent", None)
    assert law["1"]["extended_until"] == "2025-12-31"
    assert law["5"] is None
    rows = {r.decision_id: (r.next_id, r.next_step) for r in await db.scalars(select(Validity))}
    ids = {d.external_id: d.id for d in await db.scalars(select(Decision))}
    assert rows == {ids["1"]: (ids["3"], Step.extended), ids["3"]: (ids["5"], Step.permanent), ids["5"]: (None, None)}


async def test_a_new_arrangement_brings_its_own_end(client, db, laws):
    new = replace(EXTENDS, extends=(), at_latest=True)
    await apply_validity(db, [FIRST, new], [KnownOutcome(3, 1, Step.replaced, "הוארך")])
    await db.commit()
    law = await shown(client)
    assert (law["1"]["outcome"], law["1"]["followed_until"], law["1"]["followed_at_latest"]) == ("replaced", "2025-12-31", True)
    assert (law["1"]["at_latest"], law["3"]["at_latest"]) == (False, True)
    await apply_validity(db, [FIRST, replace(UNDATED, extends=())], [KnownOutcome(4, 1, Step.renewed, "הוארך")])
    await db.commit()
    db.expire_all()
    first = (await shown(client))["1"]
    assert (first["outcome"], first["followed_until"], first["followed_at_latest"]) == ("renewed", None, False)


async def test_the_last_step_can_come_from_the_published_law_of_an_unlisted_law(client, db, laws):
    step = replace(KEPT, earlier=1, quote="סעיף 12 - בטל", law_url=LAW_URL)
    await apply_validity(db, [FIRST], [step])
    await db.commit()
    assert (await shown(client))["1"]["followed_by"]["title"] == "חוק 5"


@pytest.mark.parametrize("step,problem", [
    (replace(KEPT, quote="הפך לקבוע"), "not in the summary"),
    (replace(KEPT, bill=99), "bill 99 is not stored"),
    (replace(KEPT, earlier=2), "2, which is not listed as temporary"),
    (replace(KEPT, earlier=1), "one law continues another"),
    (replace(KEPT, how=Step.extended), "belongs in `extends`"),
    (replace(KEPT, how=Step.renewed), "the new arrangement is not listed"),
    (replace(KEPT, bill=4), "needs that law in the list"),
    (replace(KEPT, bill=1), "not an earlier law"),
    (replace(KEPT, law_url="https://example.com/x.pdf"), "its address at the Knesset"),
    (replace(KEPT, confirmed_by="site owner"), "both a role and a day"),
])
async def test_a_wrong_last_step_stops_the_import(db, laws, step, problem):
    with pytest.raises(InvalidValidity, match=problem):
        await apply_validity(db, [FIRST, EXTENDS, NOTHING], [step])


async def test_a_last_step_by_a_repealed_law_goes_to_review(client, db, laws):
    law = await db.scalar(select(Decision).where(Decision.external_id == "5"))
    db.add(Repeal(decision_id=law.id, repealing_id=law.id, effective_on=date(2026, 1, 1), source_url="x", basis="ai"))
    await db.flush()
    result = await apply_validity(db, [EXTENDS_ALONE, NOTHING], [KEPT])
    await db.commit()
    assert (await shown(client))["3"]["followed_by"] is None
    assert result.to_read[3] == "followed by bill 5, which was repealed"
    assert (await db.scalar(select(Validity).where(Validity.next_id == law.id))).next_step is Step.permanent


async def test_a_last_step_whose_quote_is_gone_stays(client, db, laws):
    known, steps = [replace(EXTENDS_ALONE, **BY_PERSON), NOTHING], [replace(KEPT, **BY_PERSON)]
    await apply_validity(db, known, steps)
    await db.commit()
    before = (await shown(client))["3"]
    await change(db, 5, "נוסח אחר.")
    result = await apply_validity(db, known, steps)
    await db.commit()
    db.expire_all()
    after = (await shown(client))["3"]
    assert after == before | {"basis": "ai"} and after["followed_by"]
    assert result.to_read[5] == GONE


async def test_a_last_step_is_confirmed_with_the_rest(client, db, laws):
    known = [replace(EXTENDS_ALONE, **BY_PERSON), NOTHING]
    for step, basis in ((KEPT, "ai"), (replace(KEPT, **BY_PERSON), "person")):
        await apply_validity(db, known, [step])
        await db.commit()
        db.expire_all()
        assert (await shown(client))["3"]["basis"] == basis


async def test_the_law_page_says_when_the_summary_states_another_year(client, db, laws):
    entry = replace(FIRST, quote="עד 31 במרץ 2025", valid_until=date(2025, 3, 31), law_url=LAW_URL, summary_until=date(2024, 3, 31))
    await apply_validity(db, [entry])
    await db.commit()
    ids = {i["title"][-1]: i["id"] for i in (await client.get("/api/laws")).json()}
    assert (await client.get(f"/api/laws/{ids['1']}")).json()["validity"]["summary_until"] == "2024-03-31"
    # Not "the summary says" once it doesn't.
    await change(db, 1, "נוסח אחר.")
    await apply_validity(db, [entry])
    assert (await db.scalar(select(Validity))).summary_until is None
    await change(db, 1, SUMMARIES[1])
    for wrong in (replace(entry, summary_until=date(2023, 3, 31)), replace(entry, summary_until=date(2025, 3, 31))):
        with pytest.raises(InvalidValidity, match="another year"):
            await apply_validity(db, [wrong])


async def test_an_unlinked_extension_shows_only_the_laws_own_end(client, db, laws):
    await apply_validity(db, [FIRST, replace(EXTENDS, extends=(Extends("חוק הניסוי", unlinked="not known"),))])
    await db.commit()
    law = await shown(client)
    assert law["1"]["extended_by"] is None
    assert law["3"]["valid_until"] == "2025-12-31"


def test_the_real_list_holds_together():
    bills = [e.bill for e in KNOWN_VALIDITY]
    assert len(bills) == len(set(bills))
    for entry in KNOWN_VALIDITY:
        if entry.valid_until:
            assert entry.valid_until in dates_in(entry.quote), entry.bill
        for step in entry.extends:
            assert step.bill in bills or step.unlinked, entry.bill
    for step in KNOWN_OUTCOMES:
        assert step.earlier in bills, step.bill
        assert step.bill in bills or step.law_url, step.bill
    # Nothing counts as confirmed until a person has confirmed it.
    assert not [e.bill for e in (*KNOWN_VALIDITY, *KNOWN_OUTCOMES) if e.confirmed_by]


def test_the_example_on_the_method_page_is_true():
    """ "Extended nine times and made permanent, and counted as one law": the urban policing laws."""
    entries = {e.bill: e for e in KNOWN_VALIDITY}
    [last] = [s for s in KNOWN_OUTCOMES if s.bill == 2229620]
    assert last.how is Step.permanent
    chain = [entries[last.earlier]]
    while (earlier := chain[-1].extends[0].bill) is not None:
        chain.append(entries[earlier])
    # The first one here extended a law from before the 25th Knesset, so each is an extension.
    assert len(chain) == 9
    assert all(len(e.extends) == 1 for e in chain)
    # One that is temporary only in part would count by itself.
    assert all(e.scope is Scope.whole for e in chain)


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
