"""What nobody has checked yet about a law, and what the site says until then.

Nothing here decides whether a law repeals another or ends. People and AI answer that in
`repeals.py` and `known_validity.py`, and an answer there closes the question.
"""

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import repeals, validity
from .models import Decision, DecisionSource, Scope
from .titles import plain_name, same_name_repeals

_GOES_ON = re.compile(r"הארכ|להאריך|יוארך|תוארך|מאריך|מאריכ|הוראת קבע|הוראות קבע|לקבוע|קבועה")
_IN_BRACKETS = re.compile(r"\([^()]*\)")


def repeal_checked(bill: int) -> bool:
    return bill in repeals.REVIEWED_WITHOUT_REPEAL or any(bill == k.repealing for k in repeals.KNOWN_REPEALS)


def end_checked(bill: int) -> bool:
    return any(bill == k.bill for k in validity.KNOWN_VALIDITY)


async def _laws(db: AsyncSession) -> dict[int, Decision]:
    laws = await db.scalars(select(Decision).where(Decision.source == DecisionSource.knesset_law))
    return {int(law.external_id): law for law in laws}


def named_repeals(laws: dict[int, Decision]) -> dict[int, list[int]]:
    """{unchecked law named "… (ביטול)": the laws of that name}, by bill."""
    unchecked = {bill: law.title for bill, law in laws.items() if not repeal_checked(bill)}
    return same_name_repeals(unchecked, ((bill, law.title) for bill, law in laws.items()))


async def mark_open_questions(db: AsyncSession, settle: bool = False) -> None:
    """Open the questions about new laws. Only `settle`, after the lists were copied,
    closes any: until then the site doesn't show the answer yet."""
    laws = await _laws(db)
    # With several laws of the same name nobody knows which one is meant, so none says anything.
    maybe = {laws[named[0]].id: laws[bill].id for bill, named in named_repeals(laws).items() if len(named) == 1}
    for bill, law in laws.items():
        if settle:
            law.awaiting_check = law.found_at is not None and not (repeal_checked(bill) and end_checked(bill))
        if settle or law.id in maybe:
            law.maybe_repealed_by_id = maybe.get(law.id)
    await db.flush()


def _core(title: str) -> str:
    return " ".join(_IN_BRACKETS.sub(" ", plain_name(title)).split())


async def what_to_check(db: AsyncSession) -> list[dict]:
    """For the report: every law still waiting, and what a person should look for."""
    laws = await _laws(db)
    named = named_repeals(laws)
    temporary = {k.bill: _core(laws[k.bill].title) for k in validity.KNOWN_VALIDITY
                 if k.scope is not Scope.none and k.bill in laws}
    waiting = []
    for bill, law in sorted(laws.items()):
        if not law.awaiting_check and bill not in named:
            continue
        look = []
        if not repeal_checked(bill) and repeals.REPEAL_WORD in law.title:
            fits = named.get(bill)
            look.append(
                "may repeal another law" if fits is None
                else "is named as a repeal, and no law has that name" if not fits
                else f"is named as the repeal of {', '.join(map(str, sorted(fits)))}" + (", so nothing is shown on them" if len(fits) > 1 else "")
            )
        if not end_checked(bill):
            if validity.may_be_temporary(law.title, law.official_summary):
                look.append("may be temporary")
            earlier = [b for b, name in temporary.items() if b != bill and name == _core(law.title)]
            if earlier and _GOES_ON.search(f"{law.title} {law.official_summary or ''}"):
                look.append(f"may extend {', '.join(map(str, earlier))} or make it permanent")
        waiting.append({"bill": bill, "title": law.title, "look": look})
    return waiting
