"""What nobody has checked yet about a law, and what the site says until then.

Nothing here decides whether a law repeals another or ends. People and AI answer that in
`repeals.py` and `known_validity.py`, and an answer there closes the question.
"""

import re

from sqlalchemy import not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import repeals, validity
from .covered import COVERED
from .models import Decision, DecisionSource, Scope
from .titles import plain_name, same_name_repeals

# Laws gone from the feed that a person looked into, and what they found. The report stops
# listing them; the site still says that they are gone.
REVIEWED_MISSING: dict[int, str] = {}

_GOES_ON = re.compile(r"הארכ|להאריך|יוארך|תוארך|מאריך|מאריכ|הוראת קבע|הוראות קבע|לקבוע|קבועה")
_IN_BRACKETS = re.compile(r"\([^()]*\)")


def repeal_checked(bill: int) -> bool:
    return bill in repeals.REVIEWED_WITHOUT_REPEAL or any(bill == k.repealing for k in repeals.KNOWN_REPEALS)


def end_checked(bill: int) -> bool:
    return any(bill == k.bill for k in validity.KNOWN_VALIDITY)


async def _laws(db: AsyncSession) -> dict[int, Decision]:
    """The covered laws, by bill."""
    return {int(law.external_id): law for law in await db.scalars(select(Decision).where(COVERED))}


async def named_repeals(db: AsyncSession, laws: dict[int, Decision]) -> dict[int, list[int]]:
    """{unchecked covered law named "… (ביטול)": the laws of that name, of every Knesset}, by bill."""
    unchecked = {bill: law.title for bill, law in laws.items() if not repeal_checked(bill)}
    names = await db.execute(
        select(Decision.external_id, Decision.title).where(Decision.source == DecisionSource.knesset_law))
    return same_name_repeals(unchecked, ((int(bill), title) for bill, title in names.tuples()))


async def mark_open_questions(db: AsyncSession, settle: bool = False) -> None:
    """Open the questions about new laws. Only `settle`, after the lists were copied,
    closes any: until then the site doesn't show the answer yet."""
    laws = await _laws(db)
    # With several laws of the same name nobody knows which one is meant, so none says anything.
    # A law that is itself gone from the feed is no news of a repeal.
    maybe = {named[0]: laws[bill].id for bill, named in (await named_repeals(db, laws)).items()
             if len(named) == 1 and laws[bill].missing_since is None}
    # An older law can say it too. Nothing else here is about older laws.
    older = await db.scalars(select(Decision).where(
        Decision.source == DecisionSource.knesset_law, not_(COVERED),
        or_(Decision.maybe_repealed_by_id.is_not(None), Decision.external_id.in_([str(bill) for bill in maybe]))))
    # Those stay until the lists are copied, since the recorded repeal isn't shown yet.
    held = {law.id for bill, law in laws.items() if repeal_checked(bill) and law.missing_since is None}
    for bill, law in [*laws.items(), *((int(law.external_id), law) for law in older)]:
        if settle:
            law.awaiting_check = law.found_at is not None and not (repeal_checked(bill) and end_checked(bill))
        if settle or bill in maybe or law.maybe_repealed_by_id not in held:
            law.maybe_repealed_by_id = maybe.get(bill)
    await db.flush()


def _core(title: str) -> str:
    return " ".join(_IN_BRACKETS.sub(" ", plain_name(title)).split())


async def missing_laws(db: AsyncSession) -> list[dict]:
    """For the report: every law that is gone from the feed, until it returns or someone looked into it."""
    laws = await db.scalars(select(Decision).where(Decision.missing_since.is_not(None)).order_by(Decision.missing_since, Decision.id))
    return [
        {"bill": int(law.external_id), "title": law.title, "since": law.missing_since.date().isoformat()}
        for law in laws if int(law.external_id) not in REVIEWED_MISSING
    ]


async def what_to_check(db: AsyncSession) -> list[dict]:
    """For the report: every law still waiting, and what a person should look for."""
    laws = await _laws(db)
    named = await named_repeals(db, laws)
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
                else f"is named as the repeal of {', '.join(map(str, sorted(fits)))}" + (
                    ", so nothing is shown on them" if len(fits) > 1
                    else ", but is gone from the feed itself, so nothing is shown on it" if law.missing_since else "")
            )
        if not end_checked(bill):
            if validity.may_be_temporary(law.title, law.official_summary):
                look.append("may be temporary")
            earlier = [b for b, name in temporary.items() if b != bill and name == _core(law.title)]
            if earlier and _GOES_ON.search(f"{law.title} {law.official_summary or ''}"):
                look.append(f"may extend {', '.join(map(str, earlier))} or make it permanent")
        waiting.append({"bill": bill, "title": law.title, "look": look})
    return waiting
