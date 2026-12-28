"""Our explanations of old laws. The texts are in app/old_laws.py."""
import hashlib
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app import explanations, old_laws
from app.models import Decision, SyncOutcome
from app.old_laws import OLD_LAWS, Explanation, Published
from scripts.sync import lines

from .test_sync import feed, law, lists  # noqa: F401

APP = Path(old_laws.__file__).parent


def made_up(bill):
    return Explanation(bill, "מה שנקבע.", "מה שהשתנה.", (Published(1949, 1, 7), Published(1968, 6, 8)), date(2026, 12, 28))


@pytest.fixture
def texts(monkeypatch):
    return lambda *bills: monkeypatch.setattr(explanations, "OLD_LAWS", tuple(made_up(bill) for bill in bills))


# The first letters of the SHA-256 of each accepted text. One can go or come without the others.
ACCEPTED = {
    147941: "54dbfd69748174b0",  # חוק המעבר, תש"ט-1949
    147221: "931f317fb6c4680e",  # חוק הדגל והסמל, תש"ט-1949
    148721: "ad3e2b5e4d88dc68",  # חוק השבות, תש"י-1950
    314513: "44ee28893d22dc99",  # חוק לימוד חובה, תש"ט-1949
    150181: "382ee90558094ad7",  # חוק נכסי נפקדים, תש"י-1950
    150223: "1827f0ea35e9c1ff",  # חוק לעשיית דין בנאצים ובעוזריהם, תש"י-1950
    148168: "744b3b149bf69dba",  # חוק שעות עבודה ומנוחה, תשי"א-1951
    148764: "76e31b4a041a073f",  # חוק שיווי זכויות האשה, תשי"א-1951
    174505: "1850d57e1d929ce2",  # חוק האזרחות, תשי"ב-1952
    147360: "587bb0e4aec0cd0a",  # חוק חינוך ממלכתי, תשי"ג-1953
    148700: "fb445810c20b6d4a",  # חוק שיפוט בתי דין רבניים (נישואין וגירושין), תשי"ג-1953
    146984: "8fdea051d681815c",  # חוק הביטוח הלאומי, תשי"ד-1953
    147462: "dfa7ed0fb56d31bb",  # חוק-יסוד: מקרקעי ישראל
    172564: "aeca4df397a09866",  # חוק-יסוד: נשיא המדינה
    147449: "512a0ee2fcdfa736",  # חוק-יסוד: הממשלה (1968)
    147465: "7ee7b9c90a2573d4",  # חוק-יסוד: ירושלים בירת ישראל
    174450: "8554ca4519eddd41",  # חוק-יסוד: השפיטה
    174541: "25d7d362608af24a",  # חוק-יסוד: כבוד האדם וחירותו
    155642: "8ae0042f89a31bd8",  # חוק-יסוד: חופש העיסוק
    157723: "d184e5eba1e5aba9",  # חוק ביטוח בריאות ממלכתי, התשנ"ד-1994
}


def test_the_texts_are_the_accepted_ones():
    for one in OLD_LAWS:
        assert hashlib.sha256(f"{one.said}\n{one.since}".encode()).hexdigest()[:16] == ACCEPTED[one.bill], one.bill
    assert len({one.bill for one in OLD_LAWS}) == len(OLD_LAWS)


def test_nothing_internal_is_in_the_file():
    source = (APP / "old_laws.py").read_text()
    assert not re.search(r"note|check again|wikisource|unofficial|PM's", source, re.I)


def test_the_sources():
    for one in OLD_LAWS:
        assert one.sources and len(set(one.sources)) == len(one.sources), one.bill
        years = [source.year for source in one.sources]
        assert years == sorted(years) and 1949 <= years[0] and years[-1] <= one.checked_on.year, one.bill
        assert all(re.fullmatch(r"https://fs\.knesset\.gov\.il/(\d+)/law/\1_lsr_\d+\.pdf", source.url) for source in one.sources)


def test_only_the_pages_and_the_report_use_them():
    """So neither the AI nor any count can see them."""
    using = {path.name for path in APP.rglob("*.py") if re.search(r"^(from|import) .*\b(explanations|old_laws)\b", path.read_text(), re.M)}
    assert using == {"laws.py", "sync.py", "explanations.py"}


async def test_every_text_is_on_its_page(client, db):
    db.add_all(Decision(source="knesset_law", external_id=str(one.bill), title="חוק", term=1, source_url="https://x") for one in OLD_LAWS)
    await db.commit()
    for one in OLD_LAWS:
        id_ = await db.scalar(select(Decision.id).where(Decision.external_id == str(one.bill)))
        ours = (await client.get(f"/api/laws/{id_}")).json()["our_explanation"]
        assert ours == {"said": one.said, "since": one.since, "what_is_left": one.what_is_left, "checked_on": one.checked_on.isoformat(),
                        "sources": [{"year": source.year, "url": source.url} for source in one.sources]}


async def test_they_count_nowhere(feed, client, db, texts):  # noqa: F811
    for row in await db.scalars(select(Decision)):
        row.official_summary = None
    await db.commit()
    (await law(db, 2)).official_summary = "קובע דבר."
    db.add(Decision(source="government_decision", external_id="1", title="החלטה", term=25, source_url="https://x"))
    await db.commit()
    first = (await law(db, 1)).id
    feed.bills[1] = feed.bills[1] | {"SummaryLaw": None}

    async def answers():
        said = {path: (await client.get(path)).json() for path in ("/api/laws/summaries", "/api/coverage", "/api/domains")}
        rows = (await client.get("/api/laws")).json()
        return said, [{k: v for k, v in row.items() if k != "explained"} for row in rows], [row["id"] for row in rows if row.get("explained")]

    texts()
    before = await answers()
    assert before[-1] == []
    texts(1)
    after = await answers()
    assert after[:-1] == before[:-1] and after[-1] == [first]
    page = (await client.get(f"/api/laws/{first}")).json()
    assert page["explained"] and page["official_summary"] is page["plain_summary"] is None
    # No sync touches it.
    assert (await feed.sync()).outcome is SyncOutcome.success
    assert (await client.get(f"/api/laws/{first}")).json()["our_explanation"] == page["our_explanation"]


async def test_the_knessets_summary_takes_its_place(feed, client, db, texts):  # noqa: F811
    one = await law(db, 1)
    one.official_summary = None
    await db.commit()
    feed.bills[1] = feed.bills[1] | {"SummaryLaw": None}
    texts(1)
    assert (await feed.sync()).report["summary_came"] == []
    feed.bills[1] = feed.bills[1] | {"SummaryLaw": "קובע דבר.", "LastUpdatedDate": "2099-01-01T00:00:00"}
    run = await feed.sync()
    assert [row["bill"] for row in run.report["summary_came"]] == [1]
    assert "The Knesset has a summary now" in "\n".join(lines(run))
    page = (await client.get(f"/api/laws/{one.id}")).json()
    assert page["official_summary"] == "קובע דבר." and page["our_explanation"] is None and page["explained"] is False
    assert "explained" not in (await client.get("/api/laws")).text


async def test_a_bill_that_isnt_stored_is_a_warning(feed, texts):  # noqa: F811
    texts(1, 999999)
    run = await feed.sync()
    assert run.outcome is SyncOutcome.success and run.report["warnings"] == ["bills in app/old_laws.py that are not stored: [999999]"]
