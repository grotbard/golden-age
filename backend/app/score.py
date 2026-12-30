"""Left or right: the one place that gives a law its side, its score and the areas that go the other way.

From the stored directions, -2 to 2, of the areas in which our definitions have a left (the
negative pole) and a right. Half of the direction is the score of an area. It says how clearly the
law moves policy that way, not how good or how extreme the law is.
"""

from collections.abc import Iterable
from enum import StrEnum
from typing import NamedTuple

# Whether conscription has a left and a right. frontend/src/lib/labels.ts has the same line, for the
# names and the colours; a test holds the two together.
CONSCRIPTION_HAS_SIDES = False


class Lean(StrEnum):
    left = "left"
    right = "right"
    # The left and the right equally strong. No number.
    tie = "tie"
    # Analysed, and no direction was found. The only one with a score of 0.
    none = "none"
    # Only in an area without left and right, whose tag says it in its own words.
    own_words = "own_words"
    # It has an official summary, which waits.
    not_analysed = "not_analysed"
    # Nothing to analyse.
    no_summary = "no_summary"


class Side(NamedTuple):
    lean: Lean
    # From -1 (left) to 1 (right). Null without one number.
    score: float | None = None
    # The areas on the weaker side.
    against: tuple[str, ...] = ()


def lean_of(analysed: bool, directions: Iterable[tuple[str, int]], has_summary: bool) -> Side:
    """The side of a whole law, by the axis and the direction of each of its tags."""
    if not analysed:
        return Side(Lean.not_analysed if has_summary else Lean.no_summary)
    moving = [(axis, direction) for axis, direction in directions if direction]
    sided = [(axis, direction) for axis, direction in moving if axis != "conscription" or CONSCRIPTION_HAS_SIDES]
    if not sided:
        return Side(Lean.own_words) if moving else Side(Lean.none, 0.0)
    # The strongest area on each side, never an average, so a law has no number that no area has.
    left, right = (max((sign * direction for _, direction in sided if sign * direction > 0), default=0) for sign in (-1, 1))
    if left == right:
        return Side(Lean.tie)
    sign = 1 if right > left else -1
    against = tuple(axis for axis, direction in sided if sign * direction < 0)
    return Side(Lean.right if sign > 0 else Lean.left, sign * max(left, right) / 2, against)
