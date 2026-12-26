"""Print the laws a person has to check for an end date, as Markdown. Only reads.

    python -m scripts.end_dates

First the laws on which the two readings differed, then every analysed law past
its date and 20 random others, and last the laws that wait to be read.
"""

import argparse
import asyncio
import random
from datetime import datetime

from sqlalchemy import select

from app.db import get_db_handler
from app.known_validity import KNOWN_OUTCOMES, KNOWN_VALIDITY
from app.models import Basis, Decision, Scope, Step, Validity
from app.validity import DISPUTED as TWO_READINGS, check_validity
from app.votes import ISRAEL

SAMPLE = 20
SCOPES = {Scope.whole: "the whole law", Scope.part: "a part of it", Scope.none: "nothing"}
STEPS = {
    Step.permanent: "made permanent", Step.permanent_changed: "made permanent, with changes,",
    Step.permanent_identical: "an identical arrangement made permanent",
    Step.renewed: "a similar arrangement set again", Step.replaced: "replaced by a new arrangement",
}
OUTCOMES = {str(step.bill): step for step in KNOWN_OUTCOMES}
DISPUTED = {str(entry.bill) for entry in KNOWN_VALIDITY if entry.disputed}


def entry(law: Decision, row: Validity) -> str:
    until = row.valid_until or "no date stated"
    if row.extended_by:
        until = f"{until}, extended until {row.extended_until or 'an unstated date'} by {row.extended_by.title}"
    after = "none known"
    if row.followed_by:
        step = OUTCOMES[row.followed_by.external_id]
        until_new = f" until {row.followed_until}" if row.followed_until else ""
        after = f'{STEPS[row.outcome]}{until_new} by {row.followed_by.title} ({step.law_url or "its summary"}: "{step.quote}")'
    return "\n".join([
        f"### {law.title}",
        f"- Temporary: {SCOPES[row.scope]}",
        f"- Until: {until}",
        f"- Afterwards: {after}",
        f"- Quote{' (no longer in the summary)' if row.summary_changed else ''}: {row.quote or ('none' if row.scope is Scope.none else 'none: temporary by its title only')}",
        f"- Quoted from: {row.law_url or 'the official summary'}",
        f"- Text: {law.source_url}",
        "- [ ] Correct",
        "",
    ])


async def main(seed: int) -> None:
    today = datetime.now(ISRAEL).date()
    handler = get_db_handler()
    async with handler.session() as db:
        to_read = (await check_validity(db)).to_read
        rows = (await db.execute(
            select(Decision, Validity)
            .join(Validity, Validity.decision_id == Decision.id)
            .where(Validity.basis == Basis.ai)
            .order_by(Decision.id)
        )).tuples().all()
        titles = dict((await db.execute(select(Decision.external_id, Decision.title))).tuples().all())
    await handler.dispose()

    def past(law: Decision, row: Validity) -> bool:
        if row.outcome and row.outcome.value.startswith("permanent"):
            return False
        end = row.extended_until if row.extended_by_id else row.valid_until
        return law.analyzed_at is not None and end is not None and end < today

    disputed = [r for r in rows if r[0].external_id in DISPUTED]
    rest = [r for r in rows if r not in disputed and r[1].scope is not Scope.none]
    required = [r for r in rest if past(*r)]
    others = [r for r in rest if not past(*r)]
    sample = random.Random(seed).sample(others, min(SAMPLE, len(others)))
    print(f"# The two readings differed ({len(disputed)})\n")
    print("\n".join(entry(*r) for r in disputed))
    print(f"# Analysed laws past their date ({len(required)})\n")
    print("\n".join(entry(*r) for r in required))
    print(f"# Random others ({len(sample)} of {len(others)}, seed {seed})\n")
    print("\n".join(entry(*r) for r in sample))
    print(f"# Waiting to be read ({sum(reason != TWO_READINGS for reason in to_read.values())})\n")
    for bill, reason in sorted(to_read.items()):
        if reason == TWO_READINGS:
            continue
        print(f"- {bill} · {titles[str(bill)]} · {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seed", type=int, default=1, help="another number gives another sample")
    asyncio.run(main(parser.parse_args().seed))
