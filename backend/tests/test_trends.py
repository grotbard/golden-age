from dataclasses import replace
from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from app.bills import UnexpectedBills, import_bill_counts
from app.known_validity import Extends, KnownValidity
from app.models import (
    Basis, BillCounts, Decision, DecisionSource, FinalVote, KnessetSession, Legislator, Repeal, Scope, Validity, VoteMethod,
    VoteRecord, VoteResult,
)
from app.sessions import UnexpectedSessions, import_sessions

UTC = timezone.utc
CHECKED = datetime(2024, 1, 10, 12, tzinfo=UTC)
VOTES = [
    datetime(2023, 5, 31, 20, 59, tzinfo=UTC),  # 23:59 in Israel, still May
    datetime(2023, 5, 31, 21, 0, tzinfo=UTC),  # 00:00 on 1 June in Israel
    datetime(2023, 6, 20, 9, tzinfo=UTC),
    datetime(2023, 8, 15, 9, tzinfo=UTC),  # during the recess
    datetime(2024, 1, 3, 9, tzinfo=UTC),
]


JOINT = "הוועדה המשותפת של ועדת הכנסת וועדת הכספים"
# initiative, committee, members recorded (None: a show of hands)
ABOUT = [
    ("ממשלתית", "ועדת הכספים", 10), ("ממשלתית", "ועדת הכספים", 11), ("ממשלתית", JOINT, 120),
    ("פרטית", "הוועדה לדיון בהצעת חוק א", None), ("ועדה", "הוועדה לביטחון לאומי", 1), ("פרטית", None, None),
]


def make_law(number, vote, term=25, initiative=None, committee=None, recorded=None, title=None):
    law = Decision(source=DecisionSource.knesset_law, external_id=str(number), title=title or f"חוק {number}", term=term,
                   source_url="x", documents=[], tags=[], vote_checked_at=CHECKED, initiative=initiative, committee=committee,
                   # Published much later, which must not matter.
                   published_at=datetime(2023, 12, 1, tzinfo=UTC))
    if vote:
        law.final_vote = FinalVote(
            external_id=number, voted_at=vote, method=VoteMethod.electronic if recorded else VoteMethod.show_of_hands,
            records=[VoteRecord(legislator_id=i + 1, result=VoteResult.in_favour) for i in range(recorded or 0)])
    return law


# What was read about the laws, by number. The last two weren't read.
READ = [
    KnownValidity(0, Scope.whole, "", quote="x", extends=(Extends("x", unlinked="not stored"),)),
    KnownValidity(1, Scope.whole, "", quote="x", disputed=True),
    KnownValidity(2, Scope.part, "", quote="x", extends=(Extends("x", 0),)),
    KnownValidity(3, Scope.none, ""),
]


@pytest.fixture(autouse=True)
def read(monkeypatch):
    monkeypatch.setattr("app.trends.KNOWN_VALIDITY", READ)


@pytest.fixture
async def data(db):
    db.add_all(Legislator(id=i + 1, first_name="א", last_name=str(i)) for i in range(120))
    await db.flush()
    for number, (vote, about) in enumerate(zip([*VOTES, None], ABOUT)):
        law = make_law(number, vote, 25, *about, title="חוק חרבות ברזל" if number == 0 else None)
        law.official_summary = None if number == 5 else "תקציר"
        if number < len(READ):
            law.validity = Validity(scope=READ[number].scope, quote=READ[number].quote, basis=Basis.ai)
        db.add(law)
    db.add(Decision(source=DecisionSource.knesset_law, external_id="new", title="עוד לא נבדק", term=25,
                    source_url="x", documents=[], tags=[]))
    db.add_all([
        KnessetSession(term=25, number=1, start_date=date(2023, 5, 7), end_date=date(2023, 7, 30)),
        KnessetSession(term=25, number=2, start_date=date(2023, 10, 15), end_date=None),
        BillCounts(term=25, submitted=50, passed=2, merged=4, merged_into_passed=3, source_url="https://x", checked_at=CHECKED),
    ])
    await db.commit()


async def charts(client):
    return {c["key"]: c for c in (await client.get("/api/trends")).json()["charts"]}


def counts(chart):
    return {b["key"]: b["count"] for b in chart["bars"]}


def text(sentence):
    return "".join(p if isinstance(p, str) else p["text"] for p in sentence)


async def test_every_number_equals_its_list(client, data):
    known = {law["id"] for law in (await client.get("/api/laws")).json()}
    shown = await charts(client)
    assert list(shown) == ["decided", "pace", "rush", "temporary", "makers", "private", "committees", "war"]
    stored = set()
    for chart in shown.values():
        measures = {m["key"]: m for m in [*chart["bars"], *chart["lists"]]}
        assert len(measures) == len(chart["bars"]) + len(chart["lists"]), "a key is used twice"
        for key, measure in measures.items():
            if measure["laws"] is None:
                stored.add((chart["key"], key))
                assert measure["source_url"]
                continue
            assert measure["count"] == len(measure["laws"]) == len(set(measure["laws"])), key
            assert set(measure["laws"]) <= known and measure["list_title"]
        # A law is behind one bar at most, and a number in a sentence is its list's.
        laws = [law for bar in chart["bars"] for law in bar["laws"] or []]
        assert len(laws) == len(set(laws))
        for sentence in [chart["definition"], *chart["notes"]]:
            for link in (part for part in sentence if not isinstance(part, str)):
                count = measures[link["list"]]["count"]
                assert link["text"] in {str(count), f"{count} חוקים", "חוק אחד" if count == 1 else ""}
        # Only what the headline is about: one bar, or the two it adds up.
        assert sum(b["highlight"] for b in chart["bars"]) <= (2 if chart["key"] == "temporary" else 1)
    # Only bills that never became laws have no list.
    assert stored == {("private", "submitted"), ("private", "merged")}


async def test_counts_of_every_chart(client, data):
    shown = await charts(client)
    assert {k: n for k, n in counts(shown["decided"]).items() if n} == {"1-10": 2, "11-20": 1, "111-120": 1}
    assert {m["key"]: m["count"] for m in shown["decided"]["lists"]} == {"recorded": 4, "show-of-hands": 1, "no-vote": 1}
    assert counts(shown["makers"]) == {"government": 3, "private": 2, "committee": 1}
    assert shown["makers"]["title"] == "3 מתוך 6 חוקים התחילו כהצעה ממשלתית"
    assert counts(shown["private"]) == {"submitted": 50, "passed": 2, "merged": 3}
    assert {b["label"]: b["count"] for b in shown["committees"]["bars"]} == {
        "ועדת הכספים": 2, "ועדות משותפות": 1, "ועדות מיוחדות לחוק מסוים": 1, "הוועדה לביטחון לאומי": 1}
    assert shown["committees"]["title"] == "2 מתוך 6 חוקים הוכנו בוועדת הכספים"
    assert shown["committees"]["lists"][0]["count"] == 1
    assert shown["war"]["lists"][0]["count"] == 1


async def test_temporary_laws_are_counted_once_and_as_they_were_passed(client, data, db):
    chart = (await charts(client))["temporary"]
    assert counts(chart) == {"extends": 1, "other": 1, "part": 1, "not-found": 3}
    assert chart["title"] == "2 מתוך 6 חוקים נקבעו מראש לזמן מוגבל"
    assert text(chart["definition"]).startswith("1 מתוך 2 מאריכים הסדר קודם.")
    assert [b["key"] for b in chart["bars"] if b["highlight"]] == ["extends", "other"]
    lists = {m["key"]: m["laws"] for m in chart["lists"]}
    bars = {b["key"]: b["laws"] for b in chart["bars"]}
    assert sorted(lists["whole"]) == sorted(bars["extends"] + bars["other"])
    assert sorted(lists["read"] + lists["searched"]) == sorted(bars["not-found"])
    assert {k: len(v) for k, v in lists.items()} == {"whole": 2, "read": 1, "searched": 2, "no-summary": 1, "disputed": 1}

    # What happens to a law later doesn't move it.
    laws = {law.external_id: law for law in await db.scalars(select(Decision))}
    row = await db.scalar(select(Validity).where(Validity.decision_id == laws["0"].id))
    row.extended_by_id = laws["1"].id
    db.add(Repeal(decision_id=laws["1"].id, repealing_id=laws["3"].id, effective_on=date(2024, 1, 1), source_url="x", basis="ai"))
    await db.commit()
    assert counts((await charts(client))["temporary"]) == counts(chart)


async def test_the_ai_note_stays_until_every_entry_is_confirmed(client, data, monkeypatch):
    person = {"confirmed_by": "site owner", "confirmed_on": date(2026, 12, 26)}
    for confirmed, said in ((0, "ואף אדם עוד לא אישר אותן"), (3, "ורק חלקן אושרו בידי אדם"), (4, None)):
        monkeypatch.setattr("app.trends.KNOWN_VALIDITY", [replace(e, **person) if i < confirmed else e for i, e in enumerate(READ)])
        by_ai = (await charts(client))["temporary"]["by_ai"]
        assert said in by_ai if said else by_ai is None


async def test_a_confirmed_law_leaves_the_list_of_differing_readings(client, data, monkeypatch):
    person = {"confirmed_by": "site owner", "confirmed_on": date(2026, 12, 26)}
    url = "https://fs.knesset.gov.il/x.pdf"

    async def differing(*entries):
        monkeypatch.setattr("app.trends.KNOWN_VALIDITY", [*entries, *READ[2:]])
        chart = (await charts(client))["temporary"]
        # The sentence below the chart goes with the list.
        assert any("הקריאות נבדלו" in text(note) for note in chart["notes"]) == any(m["key"] == "disputed" for m in chart["lists"])
        return next((m for m in chart["lists"] if m["key"] == "disputed"), None)

    summary, law = replace(READ[1], disputed=True), replace(READ[0], disputed=True, law_url=url)
    both = await differing(law, summary)
    assert both["count"] == 2 and "לפי כללים קבועים, ובחוק אחד לפי הנוסח שפורסם." in both["list_about"]
    # The published law was confirmed: the sentence no longer mentions it.
    left = await differing(replace(law, **person), summary)
    assert left["count"] == 1 and "נקבעה לפי כללים קבועים. אדם" in left["list_about"]
    assert "נקבעה לפי הנוסח שפורסם. אדם" in (await differing(law, replace(summary, **person)))["list_about"]
    assert await differing(replace(law, **person), replace(summary, **person)) is None


async def test_no_temporary_chart_before_the_list_is_imported(client, data, db):
    for row in await db.scalars(select(Validity)):
        await db.delete(row)
    await db.commit()
    assert "temporary" not in await charts(client)


async def test_pace_goes_by_the_israeli_month_of_the_vote(client, data):
    out = (await client.get("/api/trends")).json()
    chart = {c["key"]: c for c in out["charts"]}["pace"]
    months = {b["key"]: b["month"] for b in chart["bars"]}
    assert counts(chart) == {
        "2023-05": 1, "2023-06": 2, "2023-07": 0, "2023-08": 1, "2023-09": 0,
        "2023-10": 0, "2023-11": 0, "2023-12": 0, "2024-01": 1,
    }
    assert {k: m["recess"] for k, m in months.items() if m["recess"]} == {
        "2023-07": "part", "2023-08": "whole", "2023-09": "whole", "2023-10": "part",
    }
    assert chart["recesses"] == [{"start": "2023-07-31", "end": "2023-10-14"}]
    assert [k for k, m in months.items() if m["partial"]] == ["2024-01"]
    assert out["as_of"] == "2024-01-10"
    assert out["voted_on"]["2"] == "2023-06-01"
    assert chart["title"] == "קצב לא אחיד: בין אפס ל־2 חוקים בחודש"
    assert [b["key"] for b in chart["bars"] if b["highlight"]] == ["2023-06"]


async def end_25(db, checked):
    last = await db.scalar(select(KnessetSession).where(KnessetSession.number == 2))
    last.end_date = date(2024, 1, 10)
    db.add(KnessetSession(term=26, number=1, start_date=date(2024, 3, 12), end_date=None))
    db.add(make_law(100, datetime(2024, 3, 20, 9, tzinfo=UTC), term=26, recorded=5))
    for law in await db.scalars(select(Decision).where(Decision.vote_checked_at.is_not(None))):
        law.vote_checked_at = checked
    await db.commit()


@pytest.mark.parametrize("day,drawn", [(date(2024, 9, 29), False), (date(2024, 9, 30), True)])
async def test_a_new_knesset_is_a_sentence_until_it_has_six_full_months(client, data, db, day, drawn):
    await end_25(db, datetime(day.year, day.month, day.day, 9, tzinfo=UTC))
    chart = (await charts(client))["pace"]
    terms = {b["key"]: b["month"]["term"] for b in chart["bars"]}
    assert [k for k, term in terms.items() if term == 25][-1] == "2024-02"
    assert (terms.get("2024-03") == 26) is drawn
    assert any("בכנסת ה־26" in text(n) for n in chart["notes"]) is not drawn
    # The recess after the last session stops before the month the next Knesset began.
    assert chart["recesses"][-1] == {"start": "2024-01-11", "end": "2024-02-29"}
    # It is in no other chart.
    assert sum(counts((await charts(client))["makers"]).values()) == 6


async def test_rush_counts_the_last_fourteen_days_of_each_session(client, data, db):
    for number, day in enumerate([date(2023, 7, 16), date(2023, 7, 17), date(2023, 7, 30), date(2023, 7, 31)], 200):
        db.add(make_law(number, datetime(day.year, day.month, day.day, 9, tzinfo=UTC), recorded=3))
    await db.commit()
    chart = (await charts(client))["rush"]
    # The session still running has no summer yet.
    assert counts(chart) == {"2023": 2}
    assert {m["key"]: m["count"] for m in chart["lists"]} == {"last-days": 2, "in-session": 6, "outside": 3, "no-vote": 1}
    # 2 of 6 laws in 14 of 85 days.
    assert chart["title"] == "באחד מאחד קיצים, גל חוקים לפני הפגרה"
    assert "33.3% מהחוקים ב־16.5% מהימים" in text(chart["definition"])


async def test_no_charts_before_the_imports(client, db):
    assert (await client.get("/api/trends")).json() == {"as_of": None, "voted_on": {}, "charts": []}


def row(id_, number, start, end, assembly=1, term=25):
    return {"Id": id_, "KnessetNum": term, "Plenum": number, "Assembly": assembly,
            "PlenumStart": f"{start}T00:00:00+03:00", "PlenumFinish": end and f"{end}T00:00:00+03:00"}


def serve(rows):
    return httpx.AsyncClient(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={"value": rows, "@odata.count": len(rows)})))


FIRST = [row(1, 1, "2023-05-07", "2023-07-30"), row(2, 1, "2023-05-07", "2023-07-30", assembly=2)]


async def test_imports_each_session_once_and_again(db, data):
    for _ in range(2):
        async with serve([*FIRST, row(3, 2, "2023-10-15", None)]) as feed:
            assert await import_sessions(db, feed) == 2
    stored = (await db.scalars(select(KnessetSession).order_by(KnessetSession.start_date))).all()
    assert [(s.number, s.start_date, s.end_date) for s in stored] == [
        (1, date(2023, 5, 7), date(2023, 7, 30)), (2, date(2023, 10, 15), None)]


@pytest.mark.parametrize("rows,message", [
    ([*FIRST, row(3, 1, "2023-05-08", "2023-07-30")], "two sets of dates"),
    ([*FIRST, row(3, 2, "2023-07-30", None)], "not over"),
    ([row(1, 1, "2023-05-07", None), row(2, 2, "2023-10-15", None)], "not over"),
    ([row(1, 1, "2023-05-07", "2023-05-01")], "ends before"),
    ([row(1, 1, "2023-05-07", None, term=24)], "no sessions for Knesset"),
])
async def test_a_contradiction_stops_the_import_and_changes_nothing(db, data, rows, message):
    async with serve(rows) as feed:
        with pytest.raises(UnexpectedSessions, match=message):
            await import_sessions(db, feed)
    assert len((await db.scalars(select(KnessetSession))).all()) == 2


def bill_feed(unions, private=(1, 2, 3, 4, 5, 6), kind="פרטית"):
    """Bills 1 and 90 passed; 90 is the government's."""
    def answer(request):
        name, wanted = request.url.path.rsplit("/", 1)[1], request.url.params.get("$filter", "")
        if name == "KNS_BillUnion":
            rows = [{"Id": i, "UnionBillID": a, "MainBillID": b} for i, (a, b) in enumerate(unions, 1)]
        elif "StatusID" in wanted:
            rows = [{"Id": 1}, {"Id": 90}]
        else:
            rows = [{"Id": i, "SubTypeDesc": kind} for i in private]
        return httpx.Response(200, json={"value": rows, "@odata.count": len(rows)})
    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


async def test_follows_merges_through_other_bills(db, data):
    # 2 directly, 3 through 4, and 5 and 6 only into each other.
    async with bill_feed([(2, 1), (3, 4), (4, 90), (5, 6), (6, 5)]) as feed:
        [counted] = await import_bill_counts(db, feed)
    assert (counted.submitted, counted.passed, counted.merged, counted.merged_into_passed) == (6, 1, 5, 3)
    assert "KnessetNum" in counted.source_url


@pytest.mark.parametrize("feed,message", [
    (bill_feed([(1, 90)]), "both passed and merged"), (bill_feed([], kind="אחרת"), "not only private"),
])
async def test_unexpected_bills_stop_the_import(db, data, feed, message):
    with pytest.raises(UnexpectedBills, match=message):
        await import_bill_counts(db, feed)
    assert (await db.scalar(select(BillCounts))).submitted == 50
