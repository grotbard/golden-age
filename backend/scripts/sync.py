"""Bring the laws, votes, sessions and bill counts up to date with the Knesset's feed.

    python -m scripts.sync --db golden_age
    python -m scripts.sync --report        # print the last report again; only reads
"""

import argparse
import asyncio
import sys

from app.db import get_db_handler
from app.models import SyncOutcome, SyncRun
from app.sync import last_report, run_sync
from scripts.target import add_target, confirm_target


def lines(run: SyncRun) -> list[str]:
    """The report, with what is most urgent first."""
    r = run.report
    out = [f"Sync of {run.started_at:%Y-%m-%d %H:%M} UTC: {run.outcome.value}"]

    def section(title: str, rows: list[str]) -> None:
        if rows:
            out.extend(["", f"{title} ({len(rows)})", *(f"- {row}" for row in rows)])

    def ids(bills: list[int]) -> list[str]:
        return [", ".join(map(str, bills))] if bills else []

    section("A CHANGED SUMMARY MAY STATE ANOTHER END. The site still shows ours", [
        f"{e['bill']}: ours is {e['ours'] or 'no date'}, the summary has {', '.join(e['summary'])}" for e in r["other_ends"]])
    section("FAILING FOR DAYS", [f"{f['step']}: {f['days']} days, since {f['since']}" for f in r["failing"]])
    section("NEEDS FIXING. If an entry of ours doesn't fit, the repeals and end dates on the site are from before", r["warnings"])
    section("Failed in this run", [f"{step}: {why}" for step, why in r["failed"].items()])
    retried = f"{run.retried} requests were tried again."
    if run.laws_checked_at:
        out += ["", f"{run.new} new, {run.changed} changed, {run.missing} gone missing. "
                f"The feed has {run.feed_count} laws and we have {run.our_count}. {retried}"]
    else:
        what = "were not read" if run.feed_count is None else f"were read ({run.feed_count}) but not saved"
        out += ["", f"THE LAWS {what.upper()}, so this run can't say which are new, changed or gone. We have {run.our_count}. {retried}"]
    section("New laws", [f"{n['bill']} · {n['title']}" + ("" if n["summary"] else " · no summary") for n in r["new"]])
    section("Waiting for a person to check", [
        f"{w['bill']} · {w['title']} · {'; '.join(w['look']) or 'no sign of a repeal or an end'}" for w in r["waiting"]])
    section("Changed laws", [
        f"{c['bill']} · {c['title']} · {', '.join(c['fields'])}" + (" · its analysis was removed" if c["analysis_removed"] else "")
        for c in r["changed"]])
    section("End dates to read", [f"{e['bill']} · {e['why']}" for e in r["ends_to_read"]])
    section("Gone from the feed, until they return or someone looks into it", [
        f"{m['bill']} · {m['title']} · since {m['since']}" for m in r["still_missing"]])
    if r["returned"]:
        section("Back in the feed", ids(r["returned"]))
    if r["votes_changed_without_a_date"]:
        section("Votes that changed though the feed gave no new date, by bill", ids(r["votes_changed_without_a_date"]))
    if r["no_final_vote"]:
        out += ["", f"No final vote yet ({len(r['no_final_vote'])}): {', '.join(map(str, r['no_final_vote']))}"]
    return out


async def main(report_only: bool) -> int:
    handler = get_db_handler()
    if report_only:
        async with handler.session() as db:
            run = await last_report(db)
        print("\n".join(lines(run)) if run else "There is no report yet.")
        await handler.dispose()
        return 0
    run = await run_sync()
    await handler.dispose()
    if run is None:
        print("Nothing was done: another sync is running.")
        return 1
    print("\n".join(lines(run)))
    return 0 if run.outcome is SyncOutcome.success else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_target(parser)
    parser.add_argument("--report", action="store_true", help="print the last report and do nothing else")
    args = parser.parse_args()
    if not args.report:
        confirm_target(args.db)
    sys.exit(asyncio.run(main(args.report)))
