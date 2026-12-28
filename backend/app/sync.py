"""Keeps the site up to date with the Knesset's feed.

One run reads everything first and then writes in steps, each in a transaction of its own,
so a step that fails leaves what was there. `sync_runs` records every run, with a report
of what a person has to check. The sync itself never decides whether a law repeals another
or ends, and never deletes a law.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from .bills import read_bill_counts, write_bill_counts
from .configuration import settings
from .covered import COVERED
from .db import DatabaseHandler, get_db_handler
from .knesset import LawChange, LawChanges, absent, apply_lists, as_utc, read_laws, read_moved, write_laws
from .models import ALSO_UNCONFIRMED, Decision, FinalVote, RoleRead, SyncOutcome, SyncRun
from .older import DAILY_LIMIT_SECONDS, OlderResult, due_in_a_row, due_today, not_read, read_older
from .official_status import compare, read_statuses, statuses_read_at, write_statuses
from .open_questions import missing_laws, what_to_check
from .explanations import explained_but_not_stored, summary_came
from .our_topics import laws_to_read, not_stored
from .repeals import InvalidRepeal
from .roles import RolesRead, read_older_roles, read_roles, write_roles
from .subjects import read_subjects, subjects_read_at, write_subjects
from .rulings import apply_rulings
from .sessions import read_sessions, write_sessions
from .validity import DISPUTED, InvalidValidity, ValidityResult
from .votes import Subject, feed_client, israeli_day, read_votes, stored_subject, stored_votes, write_votes

log = logging.getLogger("golden-age.sync")

# The steps that read the Knesset. A run succeeds when they all do.
STEPS = ("laws", "votes", "sessions", "counts", "roles")
LOCK = 4_702_518  # any number, but always the same one

DUE_AFTER = timedelta(hours=20)
# A little under a week, so a run that starts earlier than the last one doesn't skip a day.
OLDER_ROLES_AFTER = SUBJECTS_AFTER = STATUSES_AFTER = timedelta(days=6, hours=12)
CHECK_EVERY_SECONDS = 3600
# A step usually takes a few minutes.
STEP_LIMIT_SECONDS = 45 * 60
LONGEST_WAIT = timedelta(hours=8)
# The site says so when the laws were not read for this long.
STALE_AFTER = timedelta(hours=48)
# From this many days in a row a failing step comes first in the report.
FAILING_DAYS = 3


@asynccontextmanager
async def only_one(handler: DatabaseHandler) -> AsyncIterator[bool]:
    """Whether this is the only run now, in any process. Postgres lets go if the process dies."""
    if handler.config.is_sqlite:
        yield True
        return
    async with handler.engine.connect() as connection:
        # No transaction stays open during the run.
        connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        held = await connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK})
        try:
            yield bool(held)
        finally:
            if held:
                await connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK})


def _said(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:1000]


class _Run:
    """What one run found, step by step."""

    def __init__(self, handler: DatabaseHandler, client: httpx.AsyncClient) -> None:
        self.handler, self.client = handler, client
        self.failed: dict[str, str] = {}
        self.laws_checked_at: datetime | None = None
        self.feed_count: int | None = None
        self.laws: dict = {}
        self.counts: dict[str, int] = {}
        # Entries in our own lists that no longer fit.
        self.warnings: list[str] = []
        self.to_read: dict[int, str] = {}
        self.other_ends: list[dict] = []
        self.changed_votes: list[int] = []
        self.older = OlderResult()
        self.roles: RolesRead | None = None
        # The roles from before the covered Knessets: the counts and what was left out, or what went wrong.
        self.older_roles: dict = {}
        # The Knesset's subjects of laws: what changed, or what went wrong.
        self.subjects: dict = {}
        # What the Knesset's list of laws says became of them, or what went wrong.
        self.statuses: dict = {}

    async def attempt[T](self, step: str, work: Awaitable[T]) -> T | None:
        try:
            async with asyncio.timeout(STEP_LIMIT_SECONDS):
                return await work
        except TimeoutError:
            log.warning("Sync: %s took too long", step)
            self.failed[step] = f"it took over {STEP_LIMIT_SECONDS // 60} minutes and was stopped"
            return None
        except Exception as exc:  # noqa: BLE001 - every failure is recorded, and the other steps go on
            log.warning("Sync: %s failed: %s", step, _said(exc))
            self.failed[step] = _said(exc)
            return None

    async def write[T](self, work: Callable[[AsyncSession], Awaitable[T]]) -> T:
        async with self.handler.session() as db:
            result = await work(db)
            await db.commit()
            return result

    async def go(self) -> None:
        # Everything is read first. Without the laws there is nothing to look the rest up for.
        bills = await self.attempt("laws", read_laws(self.client))
        if bills is None:
            return
        self.feed_count = len(bills)
        async with self.handler.session() as db:
            ours, stored = await stored_subject(db), await stored_votes(db)
            absentees = await absent(db, bills)
        moved: list[dict] | None = []
        if absentees and (moved := await self.attempt("laws", read_moved(self.client, absentees))) is None:
            return
        subject = Subject(
            ours.bills | {bill["Id"] for bill in bills}, sorted({*ours.terms, *(bill["KnessetNum"] for bill in bills)}))
        votes = await self.attempt("votes", read_votes(self.client, subject, stored))
        sessions = await self.attempt("sessions", read_sessions(self.client, set(subject.terms)))
        counts = await self.attempt("counts", read_bill_counts(self.client, subject.terms))
        roles = await self.attempt("roles", read_roles(self.client))

        if await self.attempt("laws", self.write(lambda db: self._laws(db, bills + moved))) is None:
            # The feed gave something we don't believe, so nothing else from it is written.
            return
        self.laws_checked_at = datetime.now(timezone.utc)
        await self._lists()
        if votes is not None and await self.attempt("votes", self.write(lambda db: write_votes(db, votes))):
            self.changed_votes = votes.changed_silently
        if sessions is not None:
            await self.attempt("sessions", self.write(lambda db: write_sessions(db, sessions)))
        if counts is not None:
            await self.attempt("counts", self.write(lambda db: write_bill_counts(db, counts)))
        if roles is not None:
            self.roles = roles
            await self.attempt("roles", self.write(lambda db: write_roles(db, roles)))

    async def read_older_roles(self) -> None:
        """Once a week, since they hardly change. A failure doesn't fail the run, and the next one tries again."""
        async with self.handler.session() as db:
            last = await roles_checked_at(db, older=True)
        if last and datetime.now(timezone.utc) - last < OLDER_ROLES_AFTER:
            return
        try:
            async with asyncio.timeout(STEP_LIMIT_SECONDS):
                read, counts = await older_roles(self.handler, self.client)
            self.older_roles = counts | {"left_out": read.left_out, "odd_titles": read.odd_titles, "corrections": read.corrections}
        except Exception as exc:  # noqa: BLE001
            log.warning("Sync: the older roles failed: %s", _said(exc))
            self.older_roles = {"failed": _said(exc), "last": last and israeli_day(last).isoformat()}

    async def read_subjects(self) -> None:
        """Once a week. A failure doesn't fail the run, the tags stay, and the next run tries again."""
        async with self.handler.session() as db:
            last = await subjects_read_at(db)
        if last and datetime.now(timezone.utc) - last < SUBJECTS_AFTER:
            return
        try:
            async with asyncio.timeout(STEP_LIMIT_SECONDS):
                self.subjects = await save_subjects(self.handler, self.client)
        except Exception as exc:  # noqa: BLE001
            log.warning("Sync: the subjects of laws failed: %s", _said(exc))
            self.subjects = {"failed": _said(exc), "last": last and israeli_day(last).isoformat()}

    async def read_statuses(self) -> None:
        """Once a week, like the older laws, whose pages show them. A failure doesn't fail the run,
        the last ones stay with their day, and the next run tries again."""
        async with self.handler.session() as db:
            last = await statuses_read_at(db)
        if last and datetime.now(timezone.utc) - last < STATUSES_AFTER:
            return
        try:
            async with asyncio.timeout(STEP_LIMIT_SECONDS):
                self.statuses = await save_statuses(self.handler, self.client)
        except Exception as exc:  # noqa: BLE001
            log.warning("Sync: the statuses of laws failed: %s", _said(exc))
            self.statuses = {"failed": _said(exc), "last": last and israeli_day(last).isoformat()}

    async def _laws(self, db: AsyncSession, bills: list[dict]) -> LawChanges:
        result = await write_laws(db, bills)

        def about(change: LawChange) -> dict:
            return {"bill": int(change.law.external_id), "title": change.law.title}

        self.counts = {"new": len(result.new), "changed": len(result.changed), "missing": len(result.missing)}
        self.laws = {
            "new": [about(c) | {"summary": bool(c.law.official_summary)} for c in result.new],
            "changed": [about(c) | {"fields": c.fields, "analysis_removed": c.analysis_removed} for c in result.changed],
            "missing": [int(law.external_id) for law in result.missing],
            "returned": [int(law.external_id) for law in result.returned],
        }
        return result

    async def _lists(self) -> None:
        """Our own lists. One that doesn't fit needs a person, but it isn't the feed's fault:
        what was copied before stays, and the run can still succeed."""
        # Apart, so a mistake in another list can't keep a void law on the site as if it stands.
        try:
            if missing := await self.write(apply_rulings):
                self.warnings.append(f"bills in app/rulings.py that are not stored: {missing}")
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync: the rulings could not be copied")
            self.warnings.append(f"app/rulings.py: {_said(exc)}")
        try:
            async with self.handler.session() as db:
                if missing := await not_stored(db):
                    self.warnings.append(f"bills in app/our_topics.py that are not stored: {missing}")
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync: our topics could not be checked")
            self.warnings.append(f"app/our_topics.py: {_said(exc)}")
        try:
            async with self.handler.session() as db:
                if missing := await explained_but_not_stored(db):
                    self.warnings.append(f"bills in app/old_laws.py that are not stored: {missing}")
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync: our explanations could not be checked")
            self.warnings.append(f"app/old_laws.py: {_said(exc)}")
        try:
            _, validity = await self.write(apply_lists)
            self.to_read = _to_read(validity)
            self.other_ends = [
                {"bill": bill, "ours": ours and ours.isoformat(), "summary": [day.isoformat() for day in found]}
                for bill, (ours, found) in sorted(validity.other_ends.items())
            ]
        except InvalidValidity as exc:
            self.warnings += exc.problems
        except InvalidRepeal as exc:
            self.warnings.append(str(exc))
        except Exception as exc:  # noqa: BLE001
            log.exception("Sync: our lists could not be copied")
            self.warnings.append(_said(exc))

    def report(self) -> dict:
        """What the steps found. Needs no database, so it is there whatever fails later."""
        return {
            "other_ends": self.other_ends,
            "warnings": [*self.warnings],
            "failed": self.failed,
            **{key: self.laws.get(key, []) for key in ("new", "changed", "missing", "returned")},
            "ends_to_read": [{"bill": bill, "why": why} for bill, why in sorted(self.to_read.items())],
            "votes_changed_without_a_date": self.changed_votes,
            "roles_left_out": self.roles.left_out if self.roles else [],
            "roles_still_open": self.roles.still_open if self.roles else [],
            "odd_titles": self.roles.odd_titles if self.roles else [],
            "role_corrections": self.roles.corrections if self.roles else [],
            "older_roles": self.older_roles,
            "subjects": self.subjects,
            "statuses": self.statuses,
            "older": self.older.report(), "older_not_read": {"late": [], "failing": [], "never": []},
            "failing": [], "waiting": [], "still_missing": [], "added_by_hand": [], "no_final_vote": [], "women_to_read": [], "summary_came": [],
        }

    async def full_report(self, started: datetime) -> dict:
        """With what has to be looked up. A part that fails is a warning, and the others stay."""
        report = self.report()
        for part, look_up in (
            ("failing", lambda db: failing(db, self.failed, started)),
            ("waiting", what_to_check),
            ("still_missing", missing_laws),
            ("added_by_hand", added_by_hand),
            ("older_not_read", not_read),
            ("no_final_vote", without_final_vote),
            ("women_to_read", laws_to_read),
            ("summary_came", summary_came),
        ):
            try:
                async with self.handler.session() as db:
                    report[part] = await look_up(db)
            except Exception as exc:  # noqa: BLE001
                log.exception("Sync: the report has no %r", part)
                report["warnings"].append(f"this report is missing {part!r}: {_said(exc)}")
        return report


async def without_final_vote(db: AsyncSession) -> list[int]:
    bills = await db.scalars(
        select(Decision.external_id)
        .outerjoin(FinalVote)
        .where(COVERED, FinalVote.id.is_(None))
        .order_by(Decision.id)
    )
    return [int(bill) for bill in bills]


async def added_by_hand(db: AsyncSession) -> list[dict]:
    """For the report: the laws that someone added and the feed still doesn't have."""
    laws = await db.scalars(
        select(Decision).where(Decision.confirmed.is_(False)).order_by(Decision.found_at, Decision.id)
        .execution_options(**ALSO_UNCONFIRMED))
    return [{"bill": int(law.external_id), "title": law.title, "added": israeli_day(law.found_at).isoformat()} for law in laws]


def _to_read(validity: ValidityResult) -> dict[int, str]:
    # Known since the list was made, and shown on the site.
    return {bill: why for bill, why in validity.to_read.items() if why != DISPUTED}


async def failing(db: AsyncSession, failed: dict[str, str], now: datetime) -> list[dict]:
    """The steps of this run that also failed on the days before it. A day counts as failed
    only if the step never worked that day."""
    if not failed:
        return []
    earlier = (await db.scalars(
        select(SyncRun).where(SyncRun.outcome != SyncOutcome.running, SyncRun.started_at < now)
        .order_by(SyncRun.started_at.desc()).limit(200))).all()
    result = []
    for step in failed:
        since, days = israeli_day(now), {israeli_day(now)}
        for run in earlier:
            if step in run.failed:
                since = israeli_day(run.started_at)
                days.add(since)
            elif "laws" not in run.failed and "run" not in run.failed:
                break  # it worked
        if len(days) >= FAILING_DAYS:
            result.append({"step": step, "since": since.isoformat(), "days": len(days)})
    return result


async def run_sync(client: httpx.AsyncClient | None = None) -> SyncRun | None:
    """One run, recorded whatever happens. None if another one is running now."""
    handler = get_db_handler()
    async with only_one(handler) as alone:
        if not alone:
            return None
        started = datetime.now(timezone.utc)
        async with handler.session() as db:
            # Only one runs at a time, so any other that looks running has died.
            await db.execute(update(SyncRun).where(SyncRun.outcome == SyncOutcome.running).values(
                outcome=SyncOutcome.failed, finished_at=started, failed={"run": "it stopped in the middle"}))
            record = SyncRun(started_at=started, outcome=SyncOutcome.running, failed={})
            db.add(record)
            await db.commit()
            id_ = record.id

        async with client or feed_client() as feed:
            run = _Run(handler, feed)
            await run.go()
            async with handler.session() as db:
                record = await db.get_one(SyncRun, id_)
                record.failed = run.failed
                record.laws_checked_at = run.laws_checked_at
                record.new, record.changed, record.missing = (run.counts.get(k) for k in ("new", "changed", "missing"))
                record.feed_count = run.feed_count
                record.our_count = await db.scalar(select(func.count()).select_from(Decision).where(
                    COVERED, Decision.missing_since.is_(None)))
                record.retried = getattr(feed, "retried", 0)
                record.report = run.report()
                record.outcome = SyncOutcome.failed if run.failed else SyncOutcome.success
                record.finished_at = datetime.now(timezone.utc)
                await db.commit()
            # Last, when the run is already saved: a failure here neither fails it nor makes it wait.
            try:
                async with handler.session() as db:
                    # A feed that didn't give its newest laws is left alone.
                    terms = [] if "laws" in run.failed else await due_today(db)
                run.older = await read_older(handler, feed, terms, DAILY_LIMIT_SECONDS)
            except Exception as exc:  # noqa: BLE001
                log.exception("Sync: the older laws could not be read")
                run.warnings.append(f"the older laws: {_said(exc)}")
            # Over 200 pages, so everything else of the day is saved before it.
            if not run.failed:
                try:
                    await run.read_older_roles()
                except Exception as exc:  # noqa: BLE001
                    log.exception("Sync: the older roles could not be read")
                    run.warnings.append(f"the older roles: {_said(exc)}")
            if "laws" not in run.failed:
                try:
                    await run.read_subjects()
                except Exception as exc:  # noqa: BLE001
                    log.exception("Sync: the subjects of laws could not be read")
                    run.warnings.append(f"the subjects of laws: {_said(exc)}")
                try:
                    await run.read_statuses()
                except Exception as exc:  # noqa: BLE001
                    log.exception("Sync: the statuses of laws could not be read")
                    run.warnings.append(f"the statuses of laws: {_said(exc)}")

        # What the run did is safe now, whatever happens to the report.
        report = await run.full_report(started)
        try:
            async with handler.session() as db:
                saved = await db.get_one(SyncRun, id_)
                saved.report = report
                saved.retried = getattr(feed, "retried", 0)
                await db.commit()
                return saved
        except Exception:  # noqa: BLE001
            log.exception("Sync: the full report could not be saved")
            return record


async def next_run_at(db: AsyncSession) -> datetime | None:
    """When the next run is due. None: now."""
    runs = (await db.scalars(
        select(SyncRun).where(SyncRun.finished_at.is_not(None)).order_by(SyncRun.started_at.desc()).limit(10))).all()
    failures = 0
    for run in runs:
        if run.outcome is SyncOutcome.success:
            break
        failures += 1
    if failures:
        # 1, 2, 4 and at most 8 hours after the last one ended.
        return as_utc(runs[0].finished_at) + min(timedelta(hours=2 ** (failures - 1)), LONGEST_WAIT)
    return as_utc(runs[0].finished_at) + DUE_AFTER if runs else None


async def laws_checked_at(db: AsyncSession) -> datetime | None:
    return as_utc(await db.scalar(select(func.max(SyncRun.laws_checked_at))))


async def roles_checked_at(db: AsyncSession, older: bool = False) -> datetime | None:
    return as_utc(await db.scalar(select(func.max(RoleRead.read_at)).where(RoleRead.older.is_(older))))


async def last_report(db: AsyncSession) -> SyncRun | None:
    return await db.scalar(
        select(SyncRun).where(SyncRun.report.is_not(None)).order_by(SyncRun.started_at.desc()).limit(1))


def allowed() -> bool:
    """Whether the settings turn the sync on for the database we are connected to."""
    if not settings.sync.enabled:
        return False
    connected = make_url(settings.database.url).database
    if settings.sync.database != connected:
        log.error("The daily sync is off: GOLDEN_SYNC__DATABASE is %r, and the database is %r",
                  settings.sync.database, connected)
        return False
    return True


async def sync_forever() -> None:
    """Runs next to the API. Nothing that goes wrong here may stop the site."""
    while True:
        try:
            async with get_db_handler().session() as db:
                due = await next_run_at(db)
            if due is None or due <= datetime.now(timezone.utc):
                if run := await run_sync():
                    log.info("Sync %s: %s new, %s changed, failed: %s", run.outcome.value, run.new, run.changed,
                             ", ".join(run.failed) or "nothing")
        except Exception:  # noqa: BLE001
            log.exception("The sync could not run")
        await asyncio.sleep(CHECK_EVERY_SECONDS)


async def run_older(client: httpx.AsyncClient | None = None) -> OlderResult | None:
    """Every older Knesset in a row, for the first import. None if a sync is running now."""
    handler = get_db_handler()
    async with only_one(handler) as alone:
        if not alone:
            return None
        async with handler.session() as db:
            terms = await due_in_a_row(db)
        async with client or feed_client() as feed:
            return await read_older(handler, feed, terms, None)


async def run_roles(client: httpx.AsyncClient | None = None) -> dict[str, tuple[RolesRead, dict[str, int]] | Exception] | None:
    """The roles alone, of the covered Knessets and from before them, each saved or failed on its
    own. Not a daily check, so `sync_runs` has no row of it and the next check is due as before.
    None if a sync is running now."""
    handler = get_db_handler()
    async with only_one(handler) as alone:
        if not alone:
            return None
        result: dict[str, tuple[RolesRead, dict[str, int]] | Exception] = {}
        async with client or feed_client() as feed:
            for part, work in (("covered", covered_roles), ("older", older_roles)):
                try:
                    async with asyncio.timeout(STEP_LIMIT_SECONDS):
                        result[part] = await work(handler, feed)
                except Exception as exc:  # noqa: BLE001 - said by the command, and the other part goes on
                    result[part] = exc
        return result


async def covered_roles(handler: DatabaseHandler, client: httpx.AsyncClient) -> tuple[RolesRead, dict[str, int]]:
    return await _save_roles(handler, await read_roles(client))


async def older_roles(handler: DatabaseHandler, client: httpx.AsyncClient) -> tuple[RolesRead, dict[str, int]]:
    return await _save_roles(handler, await read_older_roles(client))


async def _save_roles(handler: DatabaseHandler, read: RolesRead) -> tuple[RolesRead, dict[str, int]]:
    async with handler.session() as db:
        counts = await write_roles(db, read)
        await db.commit()
    return read, counts


async def run_subjects(client: httpx.AsyncClient | None = None) -> dict | None:
    """Only the Knesset's subjects of laws. Not a daily check, like `run_roles`. None if a sync is
    running now."""
    handler = get_db_handler()
    async with only_one(handler) as alone:
        if not alone:
            return None
        async with client or feed_client() as feed, asyncio.timeout(STEP_LIMIT_SECONDS):
            return await save_subjects(handler, feed)


async def save_subjects(handler: DatabaseHandler, client: httpx.AsyncClient) -> dict:
    read = await read_subjects(client)
    async with handler.session() as db:
        done = await write_subjects(db, read)
        await db.commit()
    return done


async def run_statuses(client: httpx.AsyncClient | None = None) -> dict | None:
    """Only what the Knesset's list of laws says became of them. Not a daily check, like
    `run_roles`. None if a sync is running now."""
    handler = get_db_handler()
    async with only_one(handler) as alone:
        if not alone:
            return None
        async with client or feed_client() as feed, asyncio.timeout(STEP_LIMIT_SECONDS):
            return await save_statuses(handler, feed)


async def save_statuses(handler: DatabaseHandler, client: httpx.AsyncClient) -> dict:
    read = await read_statuses(client)
    async with handler.session() as db:
        counts = await write_statuses(db, read)
        await db.commit()
        return counts | await compare(db, israeli_day(datetime.now(timezone.utc)))
