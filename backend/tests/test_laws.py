from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.domains import Domain
from app.knesset import write_laws
from app.models import Basis, Decision, DecisionAnalysis, DecisionDomain
from app.tagging import Accepted, LawAnalysis, TagDraft, apply_analysis, problems_with

BILL = {
    "Id": 7, "KnessetNum": 25, "Name": " חוק לדוגמה ", "SubTypeDesc": "ממשלתית",
    "SummaryLaw": "החוק מרחיב את\nקצבת הנכות.", "PublicationDate": "2026-04-29T19:20:00+03:00",
    "KNS_Committee": {"Name": "ועדת העבודה"},
    "KNS_DocumentBill": [{"GroupTypeDesc": "חוק", "ApplicationDesc": "PDF",
                          "FilePath": "https://fs.knesset.gov.il/25\\law\\a.pdf"}],
}


def analysis(*tags):
    return LawAnalysis(plain_summary="תקציר", domains=["social"], tags=[
        {"axis": a, "direction": d, "explanation": "הסבר", "quote": q} for a, d, q in tags])


def store(law, *tags, model="m", domains=("social",), dropped=()):
    answer = analysis(*tags).model_copy(update={"domains": [Domain(d) for d in domains]})
    apply_analysis(law, Accepted(answer, model, dropped=list(dropped)))


async def load(db):
    return await db.scalar(
        select(Decision).options(selectinload(Decision.domain_rows)).execution_options(populate_existing=True))


async def test_import_tag_and_reimport(client, db):
    assert len((await write_laws(db, [BILL])).new) == 1
    await db.commit()
    law = await load(db)
    assert law.documents[0]["url"] == "https://fs.knesset.gov.il/25/law/a.pdf"

    store(law, ("welfare", -2, "קצבת הנכות"))
    await db.commit()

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
    store(await load(db), ("welfare", -2, "קצבת הנכות"), ("economy", -1, "החוק"), model="old")
    await db.commit()

    # Same axis again (unique per law), one axis gone, one new.
    store(await load(db), ("welfare", -1, "החוק מרחיב"), ("judiciary", 1, "החוק"), model="new")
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


def test_what_an_answer_must_have():
    summary = BILL["SummaryLaw"]
    good = analysis(("welfare", -2, "מרחיב את קצבת הנכות"))  # only the spaces differ from the source
    assert problems_with(good, summary) == [] == problems_with(analysis(), summary)
    # No subject has to fit.
    assert problems_with(good.model_copy(update={"domains": []}), summary) == []
    for wrong, says in (
        (analysis(("economy", 1, "ציטוט שלא קיים")), "economy"),
        (analysis(("economy", 1, " ")), "economy"),
        (analysis(("welfare", 1, "החוק"), ("welfare", 2, "החוק")), "welfare is there more than once"),
        (good.model_copy(update={"plain_summary": " "}), "plain_summary"),
        (good.model_copy(update={"domains": list(Domain)[:4]}), "at most 3"),
        (good.model_copy(update={"domains": [Domain.health] * 2}), "more than once"),
    ):
        problems = problems_with(wrong, summary)
        assert len(problems) == 1 and says in problems[0]


async def test_subject_tags_of_a_person_stay(db):
    await write_laws(db, [BILL])
    await db.commit()

    async def tags():
        await db.commit()
        db.expire_all()
        return {(row.domain.value, row.basis.value) for row in (await load(db)).domain_rows}

    store(await load(db), domains=["social", "health"])
    assert await tags() == {("social", "ai"), ("health", "ai")}
    store(await load(db), domains=["health", "finance"])
    assert await tags() == {("health", "ai"), ("finance", "ai")}
    law = await load(db)
    law.domain_rows = [DecisionDomain(domain=Domain.justice, basis=Basis.person)]
    await db.commit()
    store(await load(db), domains=["health"])
    assert await tags() == {("justice", "person")}


async def test_a_law_without_a_subject(client, db):
    await write_laws(db, [BILL])
    await db.commit()
    store(await load(db), domains=["health"])
    await db.commit()
    store(await load(db), domains=[])
    await db.commit()
    db.expire_all()
    [listed] = (await client.get("/api/laws")).json()
    detail = (await client.get(f"/api/laws/{listed['id']}")).json()
    assert listed["analyzed_at"] and "domains" not in listed and "domains_by" not in listed
    assert detail["domains"] == [] and detail["domains_by"] is None and detail["plain_summary"]


async def test_a_dropped_tag_makes_the_analysis_partial(db):
    await write_laws(db, [BILL])
    await db.commit()
    law = await load(db)
    store(law, dropped=[TagDraft(axis="economy", direction=1, explanation="הסבר", quote="לא קיים")])
    await db.commit()
    assert law.analysis_partial and law.tags == [] and law.analyzed_at
    assert [t["axis"] for t in (await db.scalar(select(DecisionAnalysis))).rejected_tags] == ["economy"]
    store(law)
    assert not law.analysis_partial
