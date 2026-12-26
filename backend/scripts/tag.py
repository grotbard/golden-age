"""Analyse laws through this machine's logged-in Claude Code.

    python -m scripts.tag --db golden_age --limit 20        newest laws first
    python -m scripts.tag --db golden_age --ids 120 163     chosen laws, by our ids
    python -m scripts.tag --db golden_age --bills 2207654   chosen laws, by the Knesset's bill numbers

Laws already analysed at the current ANALYSIS_VERSION are skipped and each
result is saved at once, so stopping and rerunning continues where it left off.
Counts against the Claude account's usage limits. A law takes one request, and up to three when
the answer has to be corrected.
"""

import argparse
import asyncio
import sys

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.axes import ANALYSIS_VERSION
from app.claude_cli import ClaudeError, ClaudeUnavailable, require_claude_login
from app.covered import COVERED
from app.db import DatabaseHandler, get_db_handler
from app.models import Decision, DecisionSource
from app.tagging import Accepted, TaggingError, analyse, apply_analysis
from scripts.target import add_target, confirm_target


async def laws_to_analyse(
    handler: DatabaseHandler, limit: int | None, ids: list[int] | None
) -> list[int]:
    query = (
        select(Decision.id)
        .where(
            COVERED,
            Decision.official_summary.is_not(None),
            or_(
                Decision.analysis_version.is_(None),
                Decision.analysis_version < ANALYSIS_VERSION,
            ),
        )
        .order_by(Decision.published_at.desc().nulls_last(), Decision.id.desc())
    )
    async with handler.session() as db:
        if ids is None:
            return list(await db.scalars(query.limit(limit)))
        known = set(await db.scalars(select(Decision.id).where(Decision.id.in_(ids))))
        if unknown := sorted(set(ids) - known):
            raise SystemExit(f"No such laws: {unknown}")
        chosen = list(await db.scalars(query.where(Decision.id.in_(ids))))
    if skipped := sorted(known - set(chosen)):
        print(f"Skipping, already analysed, without a summary, or from before the 25th Knesset: {skipped}")
    return chosen


async def ids_of(handler: DatabaseHandler, bills: list[int]) -> list[int]:
    async with handler.session() as db:
        found = {int(bill): id_ for bill, id_ in (await db.execute(
            select(Decision.external_id, Decision.id).where(
                Decision.source == DecisionSource.knesset_law, Decision.external_id.in_([str(bill) for bill in bills])))).tuples()}
    if unknown := sorted(set(bills) - found.keys()):
        raise SystemExit(f"No laws with these bill numbers: {unknown}")
    return list(found.values())


async def tag_one(handler: DatabaseHandler, decision_id: int) -> Accepted | None:
    # No transaction stays open during the slow part.
    async with handler.session() as db:
        decision = await db.get_one(Decision, decision_id)
        title, summary = decision.title, decision.official_summary
    try:
        accepted = await analyse(title, summary)
        async with handler.session() as db:
            decision = await db.get_one(
                Decision, decision_id, with_for_update=True, options=[selectinload(Decision.domain_rows)])
            if decision.official_summary != summary:
                raise TaggingError("the summary changed during the analysis")
            apply_analysis(decision, accepted)
            await db.commit()
    except (TaggingError, ClaudeError) as exc:
        print(f"✗ {title}: {type(exc).__name__}: {exc}")
        return None
    notes = [f"{len(accepted.analysis.tags)} tags"]
    if accepted.tries > 1:
        notes.append(f"accepted on try {accepted.tries}")
    if accepted.dropped:
        notes.append(f"dropped, with no real quote: {', '.join(tag.axis for tag in accepted.dropped)}")
    print(f"✓ {title}: {'; '.join(notes)}")
    return accepted


async def main(limit: int | None = None, ids: list[int] | None = None, bills: list[int] | None = None) -> int:
    handler = get_db_handler()
    done: list[Accepted] = []
    failed = 0
    stopped = None
    try:
        if bills:
            ids = await ids_of(handler, bills)
        await require_claude_login()
        todo = await laws_to_analyse(handler, limit, ids)
        # One at a time: a usage limit then costs at most the law in progress.
        for decision_id in todo:
            if accepted := await tag_one(handler, decision_id):
                done.append(accepted)
            else:
                failed += 1
    except ClaudeUnavailable as exc:
        stopped = exc
    finally:
        await handler.dispose()
    if stopped:
        print(f"Stopped: {stopped}")
    print(f"{len(done)} analysed, {failed} failed")
    print(f"{sum(a.tries > 1 for a in done)} needed a correction, {sum(len(a.dropped) for a in done)} tags were dropped")
    if stopped or failed:
        print("Run the same command again to continue.")
    return 1 if stopped or failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--limit", type=int, default=20)
    which.add_argument("--ids", type=int, nargs="+")
    which.add_argument("--bills", type=int, nargs="+")
    add_target(parser)
    args = parser.parse_args()
    confirm_target(args.db)
    sys.exit(asyncio.run(main(args.limit, args.ids, args.bills)))
