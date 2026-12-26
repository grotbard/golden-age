"""Print the laws a person has to check for an end date, as Markdown. Only reads.

    python -m scripts.end_dates

First every analysed law past its date and 20 random others, then the laws
that wait to be read.
"""

import argparse
import asyncio
import random
from datetime import datetime

from sqlalchemy import select

from app.db import get_db_handler
from app.models import Basis, Decision, Scope, Validity
from app.validity import check_validity
from app.votes import ISRAEL

SAMPLE = 20


def entry(law: Decision, row: Validity) -> str:
    until = row.valid_until or "no date in the summary"
    if row.extended_by:
        until = f"{until}, extended until {row.extended_until or 'an unstated date'} by {row.extended_by.title}"
    return "\n".join([
        f"### {law.title}",
        f"- Scope: {row.scope.value}",
        f"- Until: {until}",
        f"- Quote: {row.quote or 'none: temporary by its title only'}",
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
            .where(Validity.scope != Scope.none, Validity.basis == Basis.ai)
            .order_by(Decision.id)
        )).tuples().all()
        titles = dict((await db.execute(select(Decision.external_id, Decision.title))).tuples().all())
    await handler.dispose()

    def past(law: Decision, row: Validity) -> bool:
        end = row.extended_until if row.extended_by_id else row.valid_until
        return law.analyzed_at is not None and end is not None and end < today

    required = [r for r in rows if past(*r)]
    others = [r for r in rows if not past(*r)]
    sample = random.Random(seed).sample(others, min(SAMPLE, len(others)))
    print(f"# Analysed laws past their date ({len(required)})\n")
    print("\n".join(entry(*r) for r in required))
    print(f"# Random others ({len(sample)} of {len(others)}, seed {seed})\n")
    print("\n".join(entry(*r) for r in sample))
    print(f"# Waiting to be read ({len(to_read)})\n")
    for bill, reason in sorted(to_read.items()):
        print(f"- {bill} · {titles[str(bill)]} · {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seed", type=int, default=1, help="another number gives another sample")
    asyncio.run(main(parser.parse_args().seed))
