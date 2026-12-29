import pytest
from sqlalchemy import select

from app.knesset import write_laws
from app.models import DecisionAnalysis
from app.tagging import Accepted, LawAnalysis, apply_analysis
from app.text_corrections import CORRECTIONS

from .test_laws import BILL, load


def answer(correction, wording=None):
    """An answer with the words we corrected, or with others in the same place, and a tag that is never corrected."""
    ai = wording or correction.ai
    tags = [{"axis": "environment", "direction": 1, "explanation": "הסבר אחר", "quote": "ציטוט אחר"}]
    if correction.axis:
        tags.append({"axis": correction.axis, "direction": correction.direction or 1, "explanation": ai, "quote": correction.quote or "ציטוט"})
    return LawAnalysis(plain_summary="תקציר" if correction.axis else ai, tags=tags, domains=["social"])


async def shown(client, db, bill, *answers):
    """What every place says of the law after these analyses."""
    await write_laws(db, [BILL | {"Id": int(bill)}])
    await db.commit()
    for one in answers:
        apply_analysis(await load(db), Accepted(one, "m"))
        await db.commit()
    id_ = (await load(db)).id
    db.expire_all()
    [listed] = (await client.get("/api/laws")).json()
    law = (await client.get(f"/api/laws/{id_}")).json()
    assert (await client.get("/api/laws/summaries")).json()[str(id_)]["plain"] == law["plain_summary"]
    assert listed.get("tag_left_out", False) == law["tag_left_out"]
    # The labels, the filters and the counts are made from the list.
    assert {(t["axis"], t["direction"]) for t in listed["tags"]} == {(t["axis"], t["direction"]) for t in law["tags"]}
    return law, {t["axis"]: t["explanation"] for t in law["tags"]}


def test_the_list_itself():
    assert len(CORRECTIONS) == 7 == len({(c.bill, c.axis) for c in CORRECTIONS})
    for c in CORRECTIONS:
        assert c.why and c.ai != c.ours
        # A summary can't be left out, and only a tag that is left out needs all of its fields.
        assert c.ours or c.axis
        assert (c.ours is None) == (c.direction is not None) == (c.quote is not None)


@pytest.mark.parametrize("times", [1, 2])
@pytest.mark.parametrize("c", CORRECTIONS, ids=lambda c: f"{c.bill}-{c.axis or 'summary'}")
async def test_each_is_shown_everywhere_and_the_original_stays(client, db, c, times):
    law, tags = await shown(client, db, c.bill, *[answer(c)] * times)
    assert law["plain_summary"] == ("תקציר" if c.axis else c.ours)
    assert tags == {"environment": "הסבר אחר"} | ({c.axis: c.ours} if c.axis and c.ours else {})
    assert (law["text_corrected"], law["left_out_axes"]) == (c.ours is not None, [] if c.ours else [c.axis])
    assert law["tag_left_out"] == (c.ours is None)

    history = (await db.scalars(select(DecisionAnalysis))).all()
    original = answer(c)
    assert [(h.plain_summary, h.tags) for h in history] == [(original.plain_summary, [t.model_dump() for t in original.tags])] * times


@pytest.mark.parametrize("c", CORRECTIONS, ids=lambda c: f"{c.bill}-{c.axis or 'summary'}")
async def test_other_words_are_shown_as_they_are(client, db, c):
    # Also after an analysis that we did correct.
    law, tags = await shown(client, db, c.bill, answer(c), answer(c, c.ai + " ועוד"))
    assert (tags[c.axis] if c.axis else law["plain_summary"]) == c.ai + " ועוד"
    assert not law["text_corrected"] and law["left_out_axes"] == []


async def test_another_law_with_the_same_words_is_not_touched(client, db):
    c = CORRECTIONS[0]
    law, _ = await shown(client, db, "7", answer(c))
    assert law["plain_summary"] == c.ai and not law["text_corrected"]


async def test_a_tag_that_differs_in_its_direction_stays(client, db):
    c = next(c for c in CORRECTIONS if c.ours is None)
    other = answer(c)
    other.tags[1].direction = -c.direction
    law, tags = await shown(client, db, c.bill, other)
    assert c.axis in tags and law["left_out_axes"] == []
