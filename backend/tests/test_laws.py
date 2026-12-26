from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.knesset import upsert_bill
from app.models import Decision
from app.tagging import LawAnalysis, TaggingError, analyse, apply_analysis
from scripts import tag as tag_script

BILL = {
    "Id": 7, "KnessetNum": 25, "Name": " חוק לדוגמה ", "SubTypeDesc": "ממשלתית",
    "SummaryLaw": "החוק מרחיב את\nקצבת הנכות.", "PublicationDate": "2026-04-29T19:20:00+03:00",
    "KNS_Committee": {"Name": "ועדת העבודה"},
    "KNS_DocumentBill": [{"GroupTypeDesc": "חוק", "ApplicationDesc": "PDF",
                          "FilePath": "https://fs.knesset.gov.il/25\\law\\a.pdf"}],
}


def analysis(*tags):
    return LawAnalysis(plain_summary="תקציר", tags=[
        {"axis": a, "direction": d, "explanation": "הסבר", "quote": q} for a, d, q in tags])


async def load(db):
    return await db.scalar(select(Decision).execution_options(populate_existing=True))


async def test_import_tag_and_reimport(client, db):
    assert await upsert_bill(db, BILL) is True
    await db.commit()
    law = await load(db)
    assert law.documents[0]["url"] == "https://fs.knesset.gov.il/25/law/a.pdf"

    rejected = apply_analysis(law, analysis(
        ("welfare", -2, "מרחיב את קצבת הנכות"),   # whitespace differs from source: fine
        ("economy", 1, "ציטוט שלא קיים"),          # invented: dropped
        ("welfare", 2, "קצבת הנכות"),              # second tag on same axis: dropped
    ), "m")
    await db.commit()
    assert rejected == 2

    listed = (await client.get("/api/laws")).json()
    assert [(t["axis"], t["direction"]) for t in listed[0]["tags"]] == [("welfare", -2)]
    assert (await client.get(f"/api/laws/{law.id}")).json()["title"] == "חוק לדוגמה"
    assert (await client.get("/api/laws/999")).status_code == 404

    # Same summary keeps the analysis; a changed one invalidates it.
    assert await upsert_bill(db, BILL) is False
    await db.commit()
    assert len((await load(db)).tags) == 1
    await upsert_bill(db, BILL | {"SummaryLaw": "אחר"})
    await db.commit()
    law = await load(db)
    assert law.tags == [] and law.analyzed_at is None


async def test_unusable_model_output_is_an_error():
    reply = SimpleNamespace(stop_reason="refusal", parsed_output=None, model="m")
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=AsyncMock(return_value=reply))))
    with pytest.raises(TaggingError):
        await analyse(fake, "t", "s")


async def test_retagging_replaces_tags(db):
    await upsert_bill(db, BILL)
    await db.commit()
    apply_analysis(await load(db), analysis(("welfare", -2, "קצבת הנכות"), ("economy", -1, "החוק")), "old")
    await db.commit()

    # Same axis again (unique per law), one axis gone, one new.
    apply_analysis(await load(db), analysis(("welfare", -1, "החוק מרחיב"), ("judiciary", 1, "החוק")), "new")
    await db.commit()
    law = await load(db)
    assert {(t.axis, t.direction, t.quote) for t in law.tags} == {
        ("welfare", -1, "החוק מרחיב"), ("judiciary", 1, "החוק")}
    assert law.analysis_model == "new"


async def test_all_quotes_rejected_is_a_failure_not_no_impact(db):
    await upsert_bill(db, BILL)
    await db.commit()
    law = await load(db)
    with pytest.raises(TaggingError):
        apply_analysis(law, analysis(("economy", 1, "ציטוט שלא קיים")), "m")
    assert law.analyzed_at is None and law.analysis_version is None and law.plain_summary is None

    # The model finding nothing to tag is a valid "no impact" result.
    assert apply_analysis(law, analysis(), "m") == 0
    assert law.analyzed_at is not None and law.tags == []


async def test_tag_script_leaves_rejected_law_for_retry(db, monkeypatch, capsys):
    await upsert_bill(db, BILL)
    await upsert_bill(db, BILL | {"Id": 8, "Name": "חוק תקין"})
    await db.commit()

    async def fake_analyse(_client, title, _summary):
        quote = "קצבת הנכות" if title == "חוק תקין" else "ציטוט שלא קיים"
        return analysis(("welfare", -1, quote)), "m"

    monkeypatch.setattr(tag_script, "analyse", fake_analyse)
    monkeypatch.setattr(tag_script.anthropic, "AsyncAnthropic", lambda: None)
    # The in-memory database lives on one connection: go one law at a time,
    # and keep it open after the script finishes.
    monkeypatch.setattr(tag_script.settings.ai, "concurrency", 1)
    monkeypatch.setattr(tag_script.get_db_handler(), "dispose", AsyncMock())
    await tag_script.main(limit=10)

    assert "1 analysed, 1 failed" in capsys.readouterr().out
    rows = (await db.execute(select(Decision.title, Decision.analysis_version))).all()
    assert dict(map(tuple, rows)) == {"חוק לדוגמה": None, "חוק תקין": 1}
