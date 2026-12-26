"""Analyse laws with Claude (costs money).  Usage: python -m scripts.tag --limit 20

Newest first; skips laws already analysed at the current ANALYSIS_VERSION and
laws without an official summary. Safe to stop and rerun.
"""

import argparse
import asyncio

import anthropic
from pydantic import ValidationError
from sqlalchemy import or_, select

from app.axes import ANALYSIS_VERSION
from app.configuration import settings
from app.db import get_db_handler
from app.models import Decision
from app.tagging import TaggingError, analyse, apply_analysis


async def main(limit: int) -> None:
    handler = get_db_handler()
    async with handler.session() as db:
        ids = (
            await db.scalars(
                select(Decision.id)
                .where(
                    Decision.official_summary.is_not(None),
                    or_(
                        Decision.analysis_version.is_(None),
                        Decision.analysis_version < ANALYSIS_VERSION,
                    ),
                )
                .order_by(Decision.published_at.desc().nulls_last())
                .limit(limit)
            )
        ).all()

    client = anthropic.AsyncAnthropic()
    gate = asyncio.Semaphore(settings.ai.concurrency)
    failed = 0

    async def tag_one(decision_id: int) -> None:
        nonlocal failed
        async with gate, handler.session() as db:
            decision = await db.get_one(Decision, decision_id)
            try:
                analysis, model = await analyse(client, decision.title, decision.official_summary)
                rejected = apply_analysis(decision, analysis, model)
            except (TaggingError, ValidationError, anthropic.APIConnectionError,
                    anthropic.RateLimitError, anthropic.InternalServerError) as exc:
                failed += 1
                print(f"✗ {decision.title}: {type(exc).__name__}: {exc}")
                return
            await db.commit()
            note = f" ({rejected} rejected: quote not in source)" if rejected else ""
            print(f"✓ {decision.title}: {len(decision.tags)} tags{note}")

    # Bad credentials or a malformed request fail every law, so those propagate.
    async with asyncio.TaskGroup() as group:
        for decision_id in ids:
            group.create_task(tag_one(decision_id))
    await handler.dispose()
    print(f"Done: {len(ids) - failed} analysed, {failed} failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20)
    asyncio.run(main(parser.parse_args().limit))
