import pytest
from sqlalchemy import select

from app.knesset import write_laws
from app.models import Decision, DecisionAnalysis
from app.tagging import LawAnalysis, TaggingError, apply_analysis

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
    assert len((await write_laws(db, [BILL])).new) == 1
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
    again = await write_laws(db, [BILL])
    assert not again.new and not again.changed
    await db.commit()
    assert len((await load(db)).tags) == 1
    await write_laws(db, [BILL | {"SummaryLaw": "אחר"}])
    await db.commit()
    law = await load(db)
    assert law.tags == [] and law.analyzed_at is None


async def test_retagging_replaces_tags(db):
    await write_laws(db, [BILL])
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

    # The earlier analysis is still on record, unchanged.
    history = (await db.scalars(select(DecisionAnalysis).order_by(DecisionAnalysis.id))).all()
    assert [(h.model, [t["axis"] for t in h.tags]) for h in history] == [
        ("old", ["welfare", "economy"]), ("new", ["welfare", "judiciary"])]
    assert history[0].source_summary == law.official_summary


async def test_all_quotes_rejected_is_a_failure_not_no_impact(db):
    await write_laws(db, [BILL])
    await db.commit()
    law = await load(db)
    with pytest.raises(TaggingError):
        apply_analysis(law, analysis(("economy", 1, "ציטוט שלא קיים")), "m")
    assert law.analyzed_at is None and law.analysis_version is None and law.plain_summary is None

    # The model finding nothing to tag is a valid "no impact" result.
    assert apply_analysis(law, analysis(), "m") == 0
    assert law.analyzed_at is not None and law.tags == []
