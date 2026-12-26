"""Analyse laws through this machine's logged-in Claude Code.

    python -m scripts.tag --db golden_age --limit 20        newest laws first
    python -m scripts.tag --db golden_age --ids 120 163     chosen laws

Laws already analysed at the current ANALYSIS_VERSION are skipped and each
result is saved at once, so stopping and rerunning continues where it left off.
Counts against the Claude account's usage limits.
"""

import argparse
import asyncio
import sys

from pydantic import ValidationError
from sqlalchemy import or_, select

from app.axes import ANALYSIS_VERSION
from app.claude_cli import ClaudeError, ClaudeUnavailable, require_claude_login
from app.covered import COVERED
from app.db import DatabaseHandler, get_db_handler
from app.models import Decision
from app.tagging import TaggingError, analyse, apply_analysis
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


async def tag_one(handler: DatabaseHandler, decision_id: int) -> bool:
    # No transaction stays open during the slow part.
    async with handler.session() as db:
        decision = await db.get_one(Decision, decision_id)
        title, summary = decision.title, decision.official_summary
    try:
        analysis, model = await analyse(title, summary)
        async with handler.session() as db:
            decision = await db.get_one(Decision, decision_id, with_for_update=True)
            if decision.official_summary != summary:
                raise TaggingError("the summary changed during the analysis")
            rejected = apply_analysis(decision, analysis, model)
            await db.commit()
            kept = len(decision.tags)
    except (TaggingError, ClaudeError, ValidationError) as exc:
        print(f"✗ {title}: {type(exc).__name__}: {exc}")
        return False
    note = f" ({rejected} rejected: quote not in source)" if rejected else ""
    print(f"✓ {title}: {kept} tags{note}")
    return True


async def main(limit: int | None = None, ids: list[int] | None = None) -> int:
    handler = get_db_handler()
    done = failed = 0
    stopped = None
    try:
        await require_claude_login()
        todo = await laws_to_analyse(handler, limit, ids)
        # One at a time: a usage limit then costs at most the law in progress.
        for decision_id in todo:
            if await tag_one(handler, decision_id):
                done += 1
            else:
                failed += 1
    except ClaudeUnavailable as exc:
        stopped = exc
    finally:
        await handler.dispose()
    if stopped:
        print(f"Stopped: {stopped}")
    print(f"{done} analysed, {failed} failed")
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
    add_target(parser)
    args = parser.parse_args()
    confirm_target(args.db)
    sys.exit(asyncio.run(main(args.limit, args.ids)))
