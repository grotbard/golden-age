import json
from datetime import datetime, timezone

import pytest

from app.configuration import settings
from app.excerpt import LENGTH, official_excerpt
from app.models import Decision, DecisionSource
from app.tagging import Accepted, LawAnalysis, TagDraft, apply_analysis


def law(external_id: str, **fields) -> Decision:
    return Decision(source=DecisionSource.knesset_law, external_id=external_id,
                    source_url="https://x", documents=[], tags=[],
                    **{"term": 25, "title": f"חוק {external_id}", "official_summary": "החוק קובע הסדר חדש."} | fields)


@pytest.mark.parametrize("title,summary,expected", [
    ("חוק א, התשפ\"ו–2026", "החוק קובע הסדר.", "החוק קובע הסדר."),
    ("חוק לתיקון פקודת המשטרה (מס' 44), התשפ\"ו–2026",
     "במסגרת חוק לתיקון פקודת המשטרה (מס' 44), התשפ״ו-2026, נקבע כי תותר התזה.", "…נקבע כי תותר התזה."),
    ("חוק הרשות, התשפ\"ד–2024", "חוק הרשות, התשפ\"ד–2024 (להלן – החוק) מקים רשות.", "…מקים רשות."),
    # The law being amended has the same name and another year: not a repetition.
    ("חוק הספריות, התשפ\"ו–2026", "חוק הספריות, תשל\"ה–1975 הוחלף.", "חוק הספריות, תשל\"ה–1975 הוחלף."),
    ("חוק הגז", "חוק הגזים קובע.", "חוק הגזים קובע."),
    ("חוק הגז", "חוק הגז", "חוק הגז"),
    ("חוק הגז", None, None),
])
def test_excerpt_skips_only_a_repeated_title(title, summary, expected):
    assert official_excerpt(title, summary) == expected


def test_excerpt_cuts_at_a_word():
    text = official_excerpt("חוק", "החוק " + "מילה " * 100)
    assert len(text) <= LENGTH and text.endswith("מילה…")


async def test_lists(client, db):
    analysed, silent = law("1"), law("3", official_summary=None)
    db.add_all([analysed, law("2"), silent, law("4", term=26)])
    await db.commit()
    await db.refresh(analysed, ["domain_rows"])
    economy, welfare = (TagDraft(axis=axis, direction=1, explanation="הסבר", quote=quote)
                        for axis, quote in (("economy", "הסדר חדש"), ("welfare", "לא קיים")))
    apply_analysis(analysed, Accepted(
        LawAnalysis(plain_summary="בקיצור", tags=[economy], domains=["social"]), "m", dropped=[welfare]))
    await db.commit()

    laws = {x["id"]: x for x in (await client.get("/api/laws")).json()}
    assert {x["term"] for x in laws.values()} == {25, 26}
    assert laws[analysed.id]["tags"] == [{"axis": "economy", "direction": 1}]
    assert (await client.get("/api/laws/summaries")).json() == {
        "1": {"plain": "בקיצור"}, "2": {"official": "החוק קובע הסדר חדש."}, "4": {"official": "החוק קובע הסדר חדש."}}

    detail = (await client.get(f"/api/laws/{analysed.id}")).json()
    assert detail["analysis_partial"] is True
    assert [t["quote"] for t in detail["tags"]] == ["הסדר חדש"]
    history = (await db.scalars(analysed.analyses.select())).all()
    assert [t["axis"] for t in history[0].rejected_tags] == ["welfare"]


async def test_example_needs_a_choice_and_an_analysis(client, db, monkeypatch):
    db.add(law("77"))
    await db.commit()
    assert (await client.get("/api/laws/example")).json() is None
    monkeypatch.setattr(settings, "example_bill", "77")
    assert (await client.get("/api/laws/example")).json() is None
    (await db.get(Decision, 1)).analyzed_at = datetime.now(timezone.utc)
    await db.commit()
    assert (await client.get("/api/laws/example")).json()["title"] == "חוק 77"


async def test_long_lists_are_compressed(client, db):
    db.add_all(law(str(i)) for i in range(50))
    await db.commit()
    res = await client.get("/api/laws")
    assert res.headers["content-encoding"] == "gzip" and len(json.loads(res.text)) == 50
