"""The topic that we give ourselves. Its laws are in app/women_laws.py."""
import hashlib
import re
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select

from app import our_topics, women_laws
from app.models import Decision, DecisionDomain, DecisionSubject, SyncOutcome
from app.our_topics import NOT_WOMEN, WOMEN, KnownLaw, Rule, signs
from app.women_laws import FAMILY_VIOLENCE, LEFT_OUT, LISTED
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


def known(bill):
    return KnownLaw(bill, frozenset({Rule.subject}), "Made up.")


@pytest.fixture
def listed(monkeypatch):
    def fill(*bills, out=()):
        monkeypatch.setattr(our_topics, "WOMEN", tuple(known(bill) for bill in bills))
        monkeypatch.setattr(our_topics, "NOT_WOMEN", frozenset(out))
    return fill


def test_the_real_list_is_the_one_that_was_decided():
    """183 laws, by the file of 28 December 2026. A change to the list has to change this too."""
    assert Counter(LISTED.values()) == {"A": 86, "A+B": 40, "B": 27, "C": 30}
    said = "\n".join(sorted(f"{bill},{letters}" for bill, letters in LISTED.items()))
    assert hashlib.sha256(said.encode()).hexdigest() == "f3c3dd7ed5f5506466e3210efa3065f893015231085aeafd3625b37e65777488"
    assert [law.bill for law in WOMEN] == list(LISTED) and not NOT_WOMEN & LISTED.keys()
    # Python drops a key that is written twice without a word.
    source = Path(women_laws.__file__).read_text()
    assert len(re.findall(r'^    \d+: "', source, re.M)) == 183 and len(re.findall(r"^    \d+,  #", source, re.M)) == len(LEFT_OUT)


def test_the_reason_on_the_page():
    reasons = {law.bill: law.reason for law in WOMEN}
    by_letters = {letters: {reasons[b] for b, of in LISTED.items() if of == letters and b not in FAMILY_VIOLENCE} for letters in ("A", "A+B", "B", "C")}
    assert by_letters == {
        "A": {"החוק עוסק בנושא."}, "B": {"הוכן בוועדת הכנסת לקידום מעמד האישה."},
        "A+B": {"החוק עוסק בנושא. הוכן בוועדת הכנסת לקידום מעמד האישה."}, "C": {"תיקון לחוק שעוסק בנושא."}}
    assert len(FAMILY_VIOLENCE) == 9 and {LISTED[b] for b in FAMILY_VIOLENCE} == {"C"}
    assert {reasons[b] for b in FAMILY_VIOLENCE} == {"ועדת הכנסת לקידום מעמד האישה הכינה ארבעה תיקונים לחוק הזה."}


async def test_the_site_shows_exactly_the_list(client, db):
    others = [*LEFT_OUT][:20]
    db.add_all(Decision(source="knesset_law", external_id=str(bill), title=f"חוק {bill}", term=10 if bill % 2 else 25, source_url="https://x")
               for bill in [*LISTED, *others])
    # A law of another source with the same number isn't on the list.
    db.add(Decision(source="government_decision", external_id=str([*LISTED][0]), title="החלטה", term=25, source_url="https://x"))
    await db.commit()
    bills = {id_: int(bill) for id_, bill in (await db.execute(select(Decision.id, Decision.external_id).where(Decision.source == "knesset_law"))).tuples()}
    shown = [law["id"] for law in (await client.get("/api/laws")).json() if "our_topics" in law]
    assert len(shown) == 183 and {bills[id_] for id_ in shown} == LISTED.keys()
    assert await our_topics.laws_to_read(db) == [] == await our_topics.not_stored(db)
    page = next(id_ for id_, bill in bills.items() if bill == 163378)
    assert (await client.get(f"/api/laws/{page}")).json()["our_topic_reason"] == "החוק עוסק בנושא. הוכן בוועדת הכנסת לקידום מעמד האישה."
    out = next(id_ for id_, bill in bills.items() if bill == others[0])
    assert (await client.get(f"/api/laws/{out}")).json()["our_topic_reason"] is None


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
