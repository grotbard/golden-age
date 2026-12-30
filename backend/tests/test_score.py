import re
from pathlib import Path

import pytest

from app import score
from app.axes import AXES
from app.knesset import write_laws
from app.score import Lean, lean_of

from .test_laws import BILL, load, store

SIDED = [axis.key for axis in AXES if axis.key != "conscription"]


@pytest.mark.parametrize("axis", SIDED)
@pytest.mark.parametrize("direction, said", [
    (-2, (Lean.left, -1, ())), (-1, (Lean.left, -0.5, ())), (1, (Lean.right, 0.5, ())), (2, (Lean.right, 1, ())),
])
def test_one_area_gives_its_own_score(axis, direction, said):
    assert lean_of(True, [(axis, direction)], True) == said


@pytest.mark.parametrize("directions, lean, number, weaker", [
    # On one side: the strongest area, in any order, and never an average.
    ((2, 1), "right", 1, []), ((1, 2), "right", 1, []), ((-1, -2), "left", -1, []), ((-2, -1, -1), "left", -1, []), ((1, 1), "right", 0.5, []),
    # On both: the stronger side, however many areas the other one has.
    ((2, -1), "right", 1, [1]), ((-1, 2), "right", 1, [0]), ((-2, 1), "left", -1, [1]), ((-2, 1, 1), "left", -1, [1, 2]), ((-1, -1, 2, 1), "right", 1, [0, 1]),
    # Only equal strength is a tie.
    ((2, -2), "tie", None, []), ((1, -1), "tie", None, []), ((-1, 1, 1), "tie", None, []), ((2, 1, -2), "tie", None, []),
])
def test_several_areas(directions, lean, number, weaker):
    assert lean_of(True, zip(SIDED, directions), True) == (lean, number, tuple(SIDED[i] for i in weaker))


def test_no_direction_is_not_the_same_as_no_analysis():
    assert lean_of(True, [], True) == (Lean.none, 0, ())
    assert lean_of(False, [], True) == (Lean.not_analysed, None, ())
    assert lean_of(False, [], False) == (Lean.no_summary, None, ())


@pytest.mark.parametrize("direction", [-2, 2])
def test_conscription_has_no_side_and_no_score(direction):
    alone = ("conscription", direction)
    assert lean_of(True, [alone], True) == (Lean.own_words, None, ())
    # Another area gives its score, whichever way conscription goes.
    assert lean_of(True, [alone, ("economy", 1)], True) == (Lean.right, 0.5, ())
    assert lean_of(True, [("economy", -1), alone], True) == (Lean.left, -0.5, ())


def test_the_switch(monkeypatch):
    monkeypatch.setattr(score, "CONSCRIPTION_HAS_SIDES", True)
    assert lean_of(True, [("conscription", 2)], True) == (Lean.right, 1, ())
    assert lean_of(True, [("conscription", 2), ("economy", -1)], True) == (Lean.right, 1, ("economy",))


def test_the_switch_is_the_same_in_the_browser():
    labels = (Path(__file__).parents[2] / "frontend/src/lib/labels.ts").read_text()
    [there] = re.findall(r"^const CONSCRIPTION_HAS_SIDES: boolean = (true|false)$", labels, re.M)
    assert (there == "true") is score.CONSCRIPTION_HAS_SIDES


@pytest.mark.parametrize("tags, lean, number", [
    ((("welfare", -2, "קצבת הנכות"),), "left", -1),
    ((("welfare", -1, "קצבת הנכות"), ("economy", 2, "קצבת הנכות")), "right", 1),
    ((("welfare", -1, "קצבת הנכות"), ("economy", 1, "קצבת הנכות")), "tie", None),
    ((("conscription", 2, "קצבת הנכות"),), "own_words", None),
    ((), "none", 0),
])
async def test_the_list_and_the_page_say_the_same(client, db, tags, lean, number):
    await write_laws(db, [BILL])
    await db.commit()
    law = await load(db)
    store(law, *tags)
    await db.commit()
    [listed] = (await client.get("/api/laws")).json()
    page = (await client.get(f"/api/laws/{law.id}")).json()
    assert (page["lean"], page["score"]) == (lean, number)
    assert page["against"] == listed.get("against", []) == (["welfare"] if lean == "right" else [])
    # Null is left out of the list, and 0 isn't.
    assert listed["lean"] == lean and ("score" in listed) is (number is not None) and listed.get("score") == number


@pytest.mark.parametrize("term", [25, 12], ids=["covered", "older"])
@pytest.mark.parametrize("summary, lean", [("החוק מרחיב את הקצבה.", "not_analysed"), (None, "no_summary"), ("", "no_summary"), (" \n\t\u00a0", "no_summary")])
async def test_a_law_that_is_not_analysed(client, db, term, summary, lean):
    await write_laws(db, [BILL | {"KnessetNum": term}])
    law = await load(db)
    # As it is stored, whatever the import does with a blank one.
    law.official_summary = summary
    await db.commit()
    id_ = law.id
    db.expire_all()
    [listed] = (await client.get("/api/laws")).json()
    page = (await client.get(f"/api/laws/{id_}")).json()
    assert (page["lean"], page["score"]) == (lean, None)
    # Most laws have no summary, so the list says it by leaving the field out.
    assert listed.get("lean", "no_summary") == lean and "score" not in listed
