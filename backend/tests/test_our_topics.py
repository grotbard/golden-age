"""The topic that we give ourselves. The laws here are made up; the real list is in app/our_topics.py."""
from datetime import date

import pytest

from app import our_topics
from app.models import DecisionDomain, DecisionSubject, SyncOutcome
from app.our_topics import NOT_WOMEN, WOMEN, KnownLaw, RestsOn, Rule, signs
from scripts.sync import lines

from .test_sync import count, feed, law, lists  # noqa: F401

NAMES = (
    "הוועדה לקידום מעמד האישה", "הוועדה לקידום מעמד האישה ולשוויון מגדרי",
    "הוועדה המשותפת של הוועדה לביטחון לאומי והוועדה לקידום מעמד האישה לדיון בהצעות חוק תקיפה מינית על רקע לאומני (פ/715/25) ו-(פ/2639/25)",
    'הוועדה המשותפת של ועדת החוקה, חוק ומשפט והוועדה לקידום מעמד האישה לדיון בהצעת חוק לביטול ההתיישנות בעבירות מין (תיקוני חקיקה), התשפ"ג 2023 (פ/2559/25)',
    "הוועדה המשותפת לוועדת החינוך ולוועדה למעמד האישה לדיון בהצעות חוק בנושא זכויות הסטודנט",
    "הוועדה המשותפת לוועדה למעמד האישה ולוועדת העבודה לדיון בהצעת החוק למניעת הטרדה מינית",
)
OTHER_NAMES = (
    "הוועדה המיוחדת לקידום מעמד הילד", "ועדת העבודה והרווחה", "", None,
    "הוועדה המיוחדת לדיון בהצעת החוק בעניין השוויון בנטל ולהסדרת מעמדם של תלמידי הישיבות",
)


def known(bill, *rules):
    return KnownLaw(bill, frozenset(rules or {Rule.subject}), "Made up.", RestsOn.title, "law reviewer (AI)", date(2026, 12, 28))


@pytest.fixture
def listed(monkeypatch):
    def fill(*bills, out=()):
        monkeypatch.setattr(our_topics, "WOMEN", tuple(known(bill) for bill in bills))
        monkeypatch.setattr(our_topics, "NOT_WOMEN", frozenset(out))
    return fill


def test_the_real_list_is_whole():
    bills = [one.bill for one in WOMEN]
    assert len(set(bills)) == len(bills) and not NOT_WOMEN & set(bills)
    assert all(one.rules and one.reason.strip() and one.checked_by.strip() for one in WOMEN)
    assert all((Rule.committee in one.rules) or one.rests_on is not RestsOn.committee for one in WOMEN)


def test_the_committee_by_all_its_names():
    assert all(signs("חוק", None, name) == ["committee"] for name in NAMES)
    assert not any(signs("חוק", None, name) for name in OTHER_NAMES)


@pytest.mark.parametrize(("text", "found"), [
    ("חוק עבודת נשים", True), ("זכויות לנשים ולגברים", True), ("שכר שווה לעובדת ולעובד", True), ("משפחות חד-הוריות", True),
    ("עברייני מין", True), ("תקופת הלידה וההורות", True), ("מטעמי שוויון מגדרי", True),
    ("שוויון זכויות לאנשים עם מוגבלות", False), ("רשאי להורות על כך", False), ("עד 20 קילומטרים מגדר המערכת", False),
    ("ממונה שמינה הנגיד", False), ("אסור להפלות", False), ("השר לשוויון חברתי", False),
])
def test_whole_words_only(text, found):
    assert signs(text, None, None) == signs("חוק", text, None) == (["words"] if found else [])


async def test_it_is_shown_apart_and_nothing_else_changes(feed, client, db, listed):  # noqa: F811
    first = await law(db, 1)
    db.add_all(DecisionSubject(decision_id=first.id, subject=s) for s in ("מיסוי", "רווחה", "בריאות"))
    await db.commit()
    ids = {bill: (await law(db, bill)).id for bill in (1, 2, 3)}

    async def shown():
        rows = {row["id"]: row for row in (await client.get("/api/laws")).json()}
        pages = {bill: (await client.get(f"/api/laws/{id_}")).json() for bill, id_ in ids.items()}
        assert all(rows[id_].get("our_topics", []) == pages[bill]["our_topics"] for bill, id_ in ids.items())
        return {bill: (page["our_topics"], page["domains"], page["domains_by"]) for bill, page in pages.items()}

    listed()
    assert "our_topics" not in (await client.get("/api/laws")).text
    before = await shown()
    listed(1, 2)
    # Three of the Knesset's and ours: ours doesn't count toward "too many".
    assert await shown() == {1: (["women"], ["finance", "social", "health"], "knesset"), 2: (["women"], [], None), 3: before[3]}
    # No sync touches it, and it is stored nowhere.
    tables = await count(db, DecisionDomain), await count(db, DecisionSubject)
    assert (await feed.sync()).outcome is SyncOutcome.success
    assert (await shown())[1][0] == ["women"] and tables == (await count(db, DecisionDomain), await count(db, DecisionSubject))
    assert len((await client.get("/api/domains")).json()) == 8


async def test_the_report_names_new_laws_and_adds_none(feed, client, db, listed):  # noqa: F811
    feed.bills[500] = feed.bill(500, "חוק עבודת נשים (תיקון מס' 99)")
    feed.bills[501] = feed.bill(501, "חוק עבודת נשים (תיקון מס' 98)")
    listed()
    assert (await feed.sync()).report["women_to_read"] == [], "nothing before the list is decided"
    listed(1, out=[501])
    run = await feed.sync()
    assert [(one["bill"], one["by"]) for one in run.report["women_to_read"]] == [(500, ["words"])]
    (await law(db, 2)).committee = NAMES[0]
    await db.commit()
    assert [(one["bill"], one["by"]) for one in await our_topics.laws_to_read(db)] == [(2, ["committee"]), (500, ["words"])]
    assert "500 · חוק עבודת נשים (תיקון מס' 99) · by words" in "\n".join(lines(run))
    assert (await client.get(f"/api/laws/{(await law(db, 500)).id}")).json()["our_topics"] == []


async def test_a_bill_that_isnt_stored_is_a_warning(feed, listed):  # noqa: F811
    listed(1, 999999)
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and run.report["warnings"] == ["bills in app/our_topics.py that are not stored: [999999]"]
