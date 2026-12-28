"""Bring the laws, votes, sessions and bill counts up to date with the Knesset's feed.

    python -m scripts.sync --db golden_age
    python -m scripts.sync --db golden_age --older   # the first import of the older Knessets
    python -m scripts.sync --db golden_age --roles   # only the roles that people held
    python -m scripts.sync --db golden_age --subjects   # only what each law is about, for its coloured tags
    python -m scripts.sync --db golden_age --statuses   # only what the Knesset says became of each law
    python -m scripts.sync --report        # print the last report again; only reads
"""

import argparse
import asyncio
import sys

from app.db import get_db_handler
from app.models import SyncOutcome, SyncRun
from app.older import not_read
from app.roles import RolesRead
from app.sync import last_report, run_older, run_roles, run_statuses, run_subjects, run_sync
from scripts.target import add_target, confirm_target


COMPARED = (
    ("not_shown", "Statuses of laws in the Knesset's list that don't fit, so the site doesn't show them"),
    ("only_feed_ended", "The Knesset's list says that a law ended, and we don't"),
    ("only_we_ended", "We say that a law ended, and the Knesset's list doesn't"),
    ("other_day", "The Knesset's list has another end date than ours"),
)


def _status_counts(done: dict) -> str:
    return f"{done['laws']} laws with a status: {done['new']} new, {done['changed']} changed, {done['gone']} gone"


def _subject_lines(done: dict) -> list[str]:
    out = [f"{done['laws']} laws with a topic. Subjects: {done['new']} new, {done['gone']} gone"]
    if done["unknown"]:
        out.append(f"Subjects that we don't know, so they give no topic: {', '.join(done['unknown'])}")
    if done["too_many"]:
        out.append(f"More than three topics, so none is shown ({len(done['too_many'])}): bills {', '.join(map(str, done['too_many']))}")
    return out


def _behind(knesset: dict) -> str:
    last = f"last read {knesset['read']}" if knesset["read"] else "never read"
    failing = f", failing since {knesset['failing_since']}: {knesset['why']}" if knesset["failing_since"] else ""
    return f"Knesset {knesset['term']}: {last}{failing}"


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
    section("OLDER KNESSETS NOT READ FOR OVER TWO WEEKS", [_behind(k) for k in r["older_not_read"]["late"]])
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
    older, behind = r["older"], r["older_not_read"]
    if older["read"]:
        out += ["", "Older Knessets read: " + ", ".join(f"{k['term']} ({k['laws']} laws)" for k in older["read"])
                + f". {older['new']} new, {older['changed']} changed, {len(older['missing'])} gone missing",
                *(f"- {law['bill']} · {law['title']}" for law in older["some"])]
    section("Older Knessets that weren't read. They are tried again every day", [_behind(k) for k in behind["failing"]])
    if behind["never"]:
        out += ["", f"Older Knessets never read yet: {', '.join(map(str, behind['never']))}"]
    section("End dates to read", [f"{e['bill']} · {e['why']}" for e in r["ends_to_read"]])
    section("Gone from the feed, until they return or someone looks into it", [
        f"{m['bill']} · {m['title']} · since {m['since']}" for m in r["still_missing"]])
    # Reports from before laws could be added by hand don't have it.
    section("Added by hand, and the feed doesn't have them, so the site doesn't show them", [
        f"{a['bill']} · {a['title']} · added {a['added']}" for a in r.get("added_by_hand", [])])
    # Reports from before the list was kept don't have it.
    section("May be about women and gender equality. Read them, and add each to a list in app/our_topics.py", [
        f"{w['bill']} · {w['title']} · by {' and '.join(w['by'])}" for w in r.get("women_to_read", [])])
    # Reports from before we had explanations don't have it.
    section("The Knesset has a summary now, so our explanation isn't shown. Read both, and take ours out of app/old_laws.py", [
        f"{law['bill']} · {law['title']}" for law in r.get("summary_came", [])])
    if r["returned"]:
        section("Back in the feed", ids(r["returned"]))
    if r["votes_changed_without_a_date"]:
        section("Votes that changed though the feed gave no new date, by bill", ids(r["votes_changed_without_a_date"]))
    # Reports from before roles were read don't have them.
    section("Roles that were left out. Everything else was saved", r.get("roles_left_out", []))
    section("Without an end, though a newer Knesset began. The site shows them as held now", r.get("roles_still_open", []))
    section("Titles in the feed that don't fit their position", r.get("odd_titles", []))
    section("Rows of roles that we correct by hand", r.get("role_corrections", []))
    if older_roles := r.get("older_roles"):
        if "failed" in older_roles:
            section("Roles from before the 25th Knesset FAILED. They are tried again every day", [
                f"{older_roles['failed']} · last read {older_roles['last'] or 'never'}"])
        else:
            section("Roles from before the 25th Knesset were read", [
                f"{older_roles['roles']} roles: {older_roles['new']} new, {older_roles['changed']} changed, {older_roles['gone']} gone",
                *(f"left out: {row}" for row in older_roles["left_out"]), *older_roles["odd_titles"],
                *(f"corrected: {row}" for row in older_roles.get("corrections", []))])
    if subjects := r.get("subjects"):
        if "failed" in subjects:
            section("The Knesset's subjects of laws FAILED. The tags stay, and it is tried again every day", [
                f"{subjects['failed']} · last read {subjects['last'] or 'never'}"])
        else:
            section("The Knesset's subjects of laws were read", _subject_lines(subjects))
    if statuses := r.get("statuses"):
        if "failed" in statuses:
            section("The Knesset's statuses of laws FAILED. The last ones stay, and they are tried again every day", [
                f"{statuses['failed']} · last read {statuses['last'] or 'never'}"])
        else:
            out += ["", f"The Knesset's statuses of laws were read. {_status_counts(statuses)}"]
            for key, title in COMPARED:
                section(title, statuses[key])
    out += ["", "The feed has no court rulings. A law that the High Court voided is added by hand, in app/rulings.py."]
    if r["no_final_vote"]:
        out += ["", f"No final vote yet ({len(r['no_final_vote'])}): {', '.join(map(str, r['no_final_vote']))}"]
    return out


async def import_older() -> int:
    handler = get_db_handler()
    result = await run_older()
    async with handler.session() as db:
        never = (await not_read(db))["never"]
    await handler.dispose()
    if result is None:
        print("Nothing was done: another sync is running.")
        return 1
    for term, laws in result.read.items():
        print(f"Knesset {term}: {laws} laws")
    print(f"{len(result.new)} new laws, {len(result.changed)} changed, {len(result.missing)} gone from the feed.")
    for term, why in result.failed.items():
        print(f"Knesset {term} FAILED: {why}")
    if result.failed or never:
        print("Run it again to go on from here.")
        return 1
    return 0


def role_lines(read: RolesRead, counts: dict[str, int]) -> list[str]:
    out = [f"{counts['roles']} roles: {counts['new']} new, {counts['changed']} changed, {counts['gone']} gone."]
    for title, rows in (("Left out", read.left_out), ("Without an end, though a newer Knesset began", read.still_open),
                        ("Titles that don't fit their position", read.odd_titles),
                        ("Corrected by hand", read.corrections)):
        if rows:
            out += ["", f"{title} ({len(rows)})", *(f"- {row}" for row in rows)]
    return out


async def import_subjects() -> int:
    try:
        done = await run_subjects()
    except Exception as exc:  # noqa: BLE001 - the command says what went wrong
        print(f"FAILED, and nothing was saved. {type(exc).__name__}: {exc}")
        return 1
    finally:
        await get_db_handler().dispose()
    if done is None:
        print("Nothing was done: another sync is running.")
        return 1
    print("\n".join(_subject_lines(done)))
    return 0


async def import_statuses() -> int:
    try:
        done = await run_statuses()
    except Exception as exc:  # noqa: BLE001 - the command says what went wrong
        print(f"FAILED, and nothing was saved. {type(exc).__name__}: {exc}")
        return 1
    finally:
        await get_db_handler().dispose()
    if done is None:
        print("Nothing was done: another sync is running.")
        return 1
    print(_status_counts(done))
    for key, title in COMPARED:
        if done[key]:
            print("\n".join(["", f"{title} ({len(done[key])})", *(f"- {row}" for row in done[key])]))
    return 0


async def import_roles() -> int:
    result = await run_roles()
    await get_db_handler().dispose()
    if result is None:
        print("Nothing was done: another sync is running.")
        return 1
    for part, title in (("covered", "From the 25th Knesset on"), ("older", "Before the 25th Knesset, of everyone since the first")):
        print(f"\n{title}")
        if isinstance(done := result[part], Exception):
            print(f"FAILED, and nothing of this part was saved. {type(done).__name__}: {done}")
        else:
            print("\n".join(role_lines(*done)))
    return 1 if any(isinstance(done, Exception) for done in result.values()) else 0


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
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--report", action="store_true", help="print the last report and do nothing else")
    only.add_argument("--subjects", action="store_true", help="read what each law is about, and nothing else")
    only.add_argument("--statuses", action="store_true", help="read what the Knesset's list says became of each law, and nothing else")
    only.add_argument("--roles", action="store_true", help="read the roles that people held, and nothing else")
    only.add_argument("--older", action="store_true",
                      help="read every Knesset before the 25th that wasn't read in the last day, and nothing else")
    args = parser.parse_args()
    if not args.report:
        confirm_target(args.db)
    work = (
        import_older() if args.older else import_roles() if args.roles else import_subjects() if args.subjects
        else import_statuses() if args.statuses else main(args.report))
    sys.exit(asyncio.run(work))
