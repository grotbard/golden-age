from __future__ import annotations

import enum
import uuid
from collections.abc import Iterable
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, Integer, LargeBinary, SmallInteger,
    String, Text, UniqueConstraint, and_, event, exists, false, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, ORMExecuteState, Session, WriteOnlyMapped, column_property, mapped_column,
    relationship, with_loader_criteria,
)
from sqlalchemy.types import JSON

from .domains import Domain, topics
from .score import Lean, Side, lean_of

# BigInteger autoincrements on Postgres but not on SQLite, which tests use.
BigIntPK = BigInteger().with_variant(Integer, "sqlite")
Json = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class DecisionSource(str, enum.Enum):
    knesset_law = "knesset_law"
    government_decision = "government_decision"  # planned; no importer yet


class Basis(str, enum.Enum):
    """Who read the text that a repeal, an end date or a subject tag rests on."""

    ai = "ai"  # not yet confirmed
    # AI compared it with the official text and with news reports. No person confirmed it.
    ai_checked = "ai_checked"
    person = "person"


# The tables of citizens all begin with "citizen": a load of the laws leaves them out (scripts/load.py).
class Citizen(Base):
    """Someone with an account."""

    __tablename__ = "citizens"
    __table_args__ = (CheckConstraint("google_sub IS NOT NULL OR phone IS NOT NULL", name="a_way_in"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    # Not unique, and never used to find an account: an email can pass to another person.
    email: Mapped[str | None] = mapped_column(String(320))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    # For joining without Google, which isn't built yet.
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    # Raising it ends every session opened before.
    session_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CitizenAnswers(Base):
    """What a citizen answered in the questionnaire. Only after consent, and only encrypted."""

    __tablename__ = "citizen_answers"

    citizen_id: Mapped[int] = mapped_column(ForeignKey("citizens.id", ondelete="CASCADE"), primary_key=True)
    # {axis: {"position": -2..2, "importance": 0..2}}, by app/sealing.py
    sealed: Mapped[str] = mapped_column(Text)
    # Another one at each save, so a device with older answers can't replace newer ones unseen.
    revision: Mapped[uuid.UUID]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsentKind(str, enum.Enum):
    answers = "answers"
    # The click on Google's button that opened the account, or a later one on a newer text.
    joining = "joining"


class CitizenConsent(Base):
    """What a citizen agreed to, and when. Nothing about their device or address."""

    __tablename__ = "citizen_consents"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey("citizens.id", ondelete="CASCADE"), index=True)
    kind: Mapped[ConsentKind] = mapped_column(Enum(ConsentKind, native_enum=False, length=32, create_constraint=False))
    # Of the text they saw: app/consent.py.
    version: Mapped[str] = mapped_column(String(32))
    given_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Deleted(str, enum.Enum):
    account = "account"
    answers = "answers"


class CitizenDeletion(Base):
    """Kept a few days, and only so that restoring a backup doesn't bring it back (scripts/after_restore.py)."""

    __tablename__ = "citizen_deletions"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    # Without a link: the citizen may be gone.
    citizen_id: Mapped[int] = mapped_column(BigInteger)
    what: Mapped[Deleted] = mapped_column(Enum(Deleted, native_enum=False, length=16, create_constraint=False))
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CitizenHome(Base):
    """One row: where the accounts live (app/home.py)."""

    __tablename__ = "citizen_home"
    __table_args__ = (CheckConstraint("id = 1", name="one_home"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    # Null: the next site that asks makes it its own.
    home: Mapped[str | None] = mapped_column(String(32))
    # When every account was removed, since nobody knew who had left. The page says so.
    emptied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Decision(Base):
    """A law or government decision, whatever body issued it."""

    __tablename__ = "decisions"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    source: Mapped[DecisionSource] = mapped_column(Enum(DecisionSource, native_enum=False, length=32))
    external_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    official_summary: Mapped[str | None] = mapped_column(Text)
    initiative: Mapped[str | None] = mapped_column(String(64))
    committee: Mapped[str | None] = mapped_column(String(255))
    term: Mapped[int | None] = mapped_column(Integer, index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    source_url: Mapped[str] = mapped_column(Text)
    documents: Mapped[list] = mapped_column(Json, default=list)
    # When the feed was last searched for this law's final vote; null means never.
    vote_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # False: added by hand, and the feed doesn't have it yet. No query finds such a law unless
    # it asks for them: see _only_confirmed below.
    confirmed: Mapped[bool] = mapped_column(default=True)
    # When an import first found the law, or when it was added by hand if it isn't confirmed.
    # Null for those that were here before imports kept it.
    found_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # New, and nobody has checked yet whether it repeals another law or is temporary.
    awaiting_check: Mapped[bool] = mapped_column(default=False)
    # When the law was first absent from a complete read of the feed.
    missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A law with this one's name plus "(ביטול)", until someone checks what it repeals.
    maybe_repealed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id", ondelete="SET NULL", name="decisions_maybe_repealed_by_id_fkey")
    )

    # Filled by scripts/tag.py; null means "not analysed yet".
    plain_summary: Mapped[str | None] = mapped_column(Text)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    analysis_model: Mapped[str | None] = mapped_column(String(64))
    analysis_version: Mapped[int | None] = mapped_column(SmallInteger)
    # Some tags failed the checks, so the ones shown may not tell the whole story.
    analysis_partial: Mapped[bool] = mapped_column(default=False, server_default=false())

    maybe_repealed_by: Mapped[Decision | None] = relationship(
        foreign_keys=maybe_repealed_by_id, remote_side=id, lazy="selectin", join_depth=1,
    )
    tags: Mapped[list[DecisionTag]] = relationship(
        back_populates="decision", cascade="all, delete-orphan", lazy="selectin"
    )
    # What it is about. Loaded only where it is asked for.
    domain_rows: Mapped[list[DecisionDomain]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    # The Knesset's own subjects. Loaded with them.
    subject_rows: Mapped[list[DecisionSubject]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    final_vote: Mapped[FinalVote | None] = relationship(
        back_populates="decision", cascade="all, delete-orphan", passive_deletes=True
    )
    # The later law that repealed this one.
    repeal: Mapped[Repeal | None] = relationship(
        back_populates="decision", foreign_keys="Repeal.decision_id", lazy="selectin",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    # The earlier laws this one repealed.
    repeals: Mapped[list[Repeal]] = relationship(
        back_populates="repealing", foreign_keys="Repeal.repealing_id",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    # What the High Court ruled on it.
    rulings: Mapped[list[Ruling]] = relationship(
        lazy="selectin", order_by="Ruling.ruled_on", cascade="all, delete-orphan", passive_deletes=True,
    )
    # Whether the law was passed for a limited time.
    validity: Mapped[Validity | None] = relationship(
        foreign_keys="Validity.decision_id", lazy="selectin",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    # Write-only: append without loading the history.
    analyses: WriteOnlyMapped[DecisionAnalysis] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def domains(self) -> list[Domain]:
        """In the order of the list of tags."""
        return domains_of(((row.domain, row.basis) for row in self.domain_rows), (row.subject for row in self.subject_rows))[0]

    @property
    def domains_by(self) -> str | None:
        return domains_of(((row.domain, row.basis) for row in self.domain_rows), (row.subject for row in self.subject_rows))[1]

    @property
    def _side(self) -> Side:
        return lean_of(
            self.analyzed_at is not None, ((tag.axis, tag.direction) for tag in self.tags),
            bool(self.official_summary and self.official_summary.strip()))

    @property
    def lean(self) -> Lean:
        return self._side.lean

    @property
    def score(self) -> float | None:
        return self._side.score

    @property
    def against(self) -> list[str]:
        return list(self._side.against)


def domains_of(given: Iterable[tuple[Domain, Basis]], subjects: Iterable[str]) -> tuple[list[Domain], str | None]:
    """What a law is about, and who says so: a person, else the Knesset, else AI."""
    given = list(given)
    person = {domain for domain, basis in given if basis is Basis.person}
    ai = {domain for domain, _ in given}
    for by, found in (("person", person), ("knesset", set(topics(subjects))), ("ai", ai)):
        if found:
            return [domain for domain in Domain if domain in found], by
    return [], None


# The execution option of the few queries that also want the laws that aren't confirmed.
ALSO_UNCONFIRMED = {"also_unconfirmed": True}


@event.listens_for(Session, "do_orm_execute")
def _only_confirmed(state: ORMExecuteState) -> None:
    """The one place that hides laws the feed doesn't have yet, from every query on laws there is
    or will be: a new one that forgets about them can't show them or disturb the sync."""
    if (
        state.is_select and not state.is_column_load and not state.is_relationship_load
        and not state.execution_options.get("also_unconfirmed")
    ):
        state.statement = state.statement.options(with_loader_criteria(Decision, Decision.confirmed))


class DecisionDomain(Base):
    """One of the fixed tags that say what a law is about. The API sets them for a person."""

    __tablename__ = "decision_domains"

    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True)
    domain: Mapped[Domain] = mapped_column(
        Enum(Domain, native_enum=False, length=16, create_constraint=True, name="known_domain",
             values_callable=lambda domains: [domain.value for domain in domains]),
        primary_key=True,
    )
    basis: Mapped[Basis] = mapped_column(Enum(Basis, native_enum=False, length=16))


class DecisionSubject(Base):
    """One of the Knesset's own subjects of the law that this one sets or amends, in its words.
    `subjects.py` groups them into topics."""

    __tablename__ = "decision_subjects"

    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)


class SubjectRead(Base):
    """When all of the subjects were read."""

    __tablename__ = "subject_reads"

    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)


class DecisionTag(Base):
    """How far a decision moves policy along one axis, with its evidence."""

    __tablename__ = "decision_tags"
    __table_args__ = (
        UniqueConstraint("decision_id", "axis"),
        CheckConstraint("direction BETWEEN -2 AND 2 AND direction <> 0", name="direction_range"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id", ondelete="CASCADE"))
    axis: Mapped[str] = mapped_column(String(32))
    direction: Mapped[int] = mapped_column(SmallInteger)
    explanation: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)

    decision: Mapped[Decision] = relationship(back_populates="tags")


class DecisionAnalysis(Base):
    """Every analysis ever accepted, as it was. Rows are never changed.

    `decisions` and `decision_tags` hold the current one, which the site shows.
    """

    __tablename__ = "decision_analyses"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), index=True
    )
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    model: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(SmallInteger)
    # The official text that was analysed; the quotes come from it.
    source_summary: Mapped[str] = mapped_column(Text)
    plain_summary: Mapped[str] = mapped_column(Text)
    # Both are [{axis, direction, explanation, quote}].
    tags: Mapped[list] = mapped_column(Json)
    rejected_tags: Mapped[list] = mapped_column(Json, default=list, server_default="[]")


# There was an analysis and there is none now: the summary it quoted has changed.
Decision.analysis_removed = column_property(
    and_(
        Decision.analyzed_at.is_(None),
        exists().where(DecisionAnalysis.decision_id == Decision.id).correlate_except(DecisionAnalysis),
    )
)


class SyncOutcome(str, enum.Enum):
    running = "running"
    success = "success"
    failed = "failed"


class SyncRun(Base):
    """One attempt to bring the laws up to date with the Knesset's feed. See app/sync.py."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[SyncOutcome] = mapped_column(Enum(SyncOutcome, native_enum=False, length=16))
    # Set once the laws were read and written, whatever happened to the other steps.
    laws_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # {step: what went wrong}
    failed: Mapped[dict] = mapped_column(Json, default=dict)
    new: Mapped[int | None] = mapped_column(Integer)
    # Laws whose stored fields really changed.
    changed: Mapped[int | None] = mapped_column(Integer)
    # Laws that went missing in this run.
    missing: Mapped[int | None] = mapped_column(Integer)
    feed_count: Mapped[int | None] = mapped_column(Integer)
    # Ours, without those that are missing from the feed.
    our_count: Mapped[int | None] = mapped_column(Integer)
    # Requests that had to be tried again.
    retried: Mapped[int | None] = mapped_column(Integer)
    report: Mapped[dict | None] = mapped_column(Json)


class OlderRead(Base):
    """When the laws of a Knesset before the covered ones were last read. The sync reads a few
    Knessets a day, each on its own. No row: never tried."""

    __tablename__ = "older_reads"

    term: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    # The last read that was saved.
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The first failure after it, and what went wrong the last time. Null when the last read worked.
    failing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class Repeal(Base):
    """A law that a later law repealed. Copied from app/repeals.py by the import."""

    __tablename__ = "repeals"
    __table_args__ = (
        CheckConstraint(
            "(basis = 'person') = (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL)",
            name="person_confirmed",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), unique=True
    )
    repealing_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), index=True
    )
    # The day the repeal applies from, which can be before it was published.
    effective_on: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    # The repealed law had not come into force yet.
    before_start: Mapped[bool] = mapped_column(default=False, server_default=false())
    basis: Mapped[Basis] = mapped_column(Enum(Basis, native_enum=False, length=16))
    # A role, never a name.
    confirmed_by: Mapped[str | None] = mapped_column(String(64))
    confirmed_on: Mapped[date | None] = mapped_column(Date)

    decision: Mapped[Decision] = relationship(
        back_populates="repeal", foreign_keys=decision_id, lazy="joined"
    )
    repealing: Mapped[Decision] = relationship(
        back_populates="repeals", foreign_keys=repealing_id, lazy="joined"
    )


class RepealReview(Base):
    """A law someone should read, in case it repeals another. Never shown on the site."""

    __tablename__ = "repeal_reviews"

    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True
    )
    reason: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(Text)


class Effect(str, enum.Enum):
    """What a ruling did to a law."""

    void = "void"  # all of it
    partly_void = "partly_void"
    postponed = "postponed"
    # Part of it, until a final ruling.
    frozen = "frozen"


class Ruling(Base):
    """What the High Court of Justice ruled on a law. Copied from app/rulings.py by the import."""

    __tablename__ = "rulings"
    __table_args__ = (
        UniqueConstraint("decision_id", "case_number"),
        CheckConstraint("effect <> 'partly_void' OR void_part IS NOT NULL", name="part_is_named"),
        CheckConstraint("effect <> 'postponed' OR effective_on IS NOT NULL", name="postponed_until"),
        CheckConstraint("effect <> 'frozen' OR checked_on IS NOT NULL", name="frozen_when_checked"),
        CheckConstraint(
            "(basis = 'person') = (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL)",
            name="person_confirmed",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id", ondelete="CASCADE"))
    case_number: Mapped[str] = mapped_column(String(32))
    ruled_on: Mapped[date] = mapped_column(Date)
    effect: Mapped[Effect] = mapped_column(
        Enum(Effect, native_enum=False, length=16, create_constraint=True, name="known_effect"))
    # Null: the ruling doesn't name a day.
    effective_on: Mapped[date | None] = mapped_column(Date)
    void_part: Mapped[str | None] = mapped_column(Text)
    # When someone last looked whether a frozen part got its final ruling.
    checked_on: Mapped[date | None] = mapped_column(Date)
    quote: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    basis: Mapped[Basis] = mapped_column(Enum(Basis, native_enum=False, length=16))
    # A role, never a name.
    confirmed_by: Mapped[str | None] = mapped_column(String(64))
    confirmed_on: Mapped[date | None] = mapped_column(Date)


class Scope(str, enum.Enum):
    whole = "whole"
    part = "part"
    none = "none"


class Step(str, enum.Enum):
    """What a later law did with a temporary one."""

    extended = "extended"
    permanent = "permanent"
    permanent_changed = "permanent_changed"
    # Another law set the same arrangement, with no end.
    permanent_identical = "permanent_identical"
    # A similar temporary arrangement was set again after it ended.
    renewed = "renewed"
    # A new temporary arrangement replaced it.
    replaced = "replaced"


class Validity(Base):
    """What of a law is temporary, and until when. Copied from app/validity.py by the import."""

    __tablename__ = "validity"
    __table_args__ = (
        CheckConstraint(
            "(basis = 'person') = (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL)",
            name="person_confirmed",
        ),
        CheckConstraint(
            "scope <> 'none' OR (valid_until IS NULL AND extended_by_id IS NULL AND next_id IS NULL AND followed_by_id IS NULL)",
            name="only_temporary_ends",
        ),
        CheckConstraint("valid_until IS NULL OR quote IS NOT NULL", name="date_is_quoted"),
        CheckConstraint(
            "extended_until IS NULL OR extended_by_id IS NOT NULL", name="extension_has_a_law"
        ),
        CheckConstraint(
            "(followed_by_id IS NULL) = (outcome IS NULL) AND (next_id IS NULL) = (next_step IS NULL)"
            " AND (outcome IS NULL OR outcome <> 'extended')"
            " AND (followed_until IS NULL OR outcome IN ('renewed', 'replaced'))",
            name="outcome_has_a_law",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), unique=True
    )
    # "none": read, and nothing in it ends.
    scope: Mapped[Scope] = mapped_column(Enum(Scope, native_enum=False, length=16))
    # The last day, as the text states it. Null: temporary with no stated date.
    valid_until: Mapped[date | None] = mapped_column(Date)
    # It can end before that date.
    at_latest: Mapped[bool] = mapped_column(default=False)
    # Null: only the title says it is temporary.
    quote: Mapped[str | None] = mapped_column(Text)
    # Where the published law is, when the quote is from it and not from the summary.
    law_url: Mapped[str | None] = mapped_column(Text)
    # The end the summary states instead, when it isn't the published law's.
    summary_until: Mapped[date | None] = mapped_column(Date)
    # The quote is gone from the summary, and nobody has read the new one.
    summary_changed: Mapped[bool] = mapped_column(default=False)
    # The last known law that extended it, and that law's own date, if it states one.
    extended_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), index=True
    )
    extended_until: Mapped[date | None] = mapped_column(Date)
    # The last step: the law that made it permanent or replaced it, and the new end, if any.
    followed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), index=True
    )
    outcome: Mapped[Step | None] = mapped_column(Enum(Step, native_enum=False, length=32))
    followed_until: Mapped[date | None] = mapped_column(Date)
    # The new arrangement can end before that date.
    followed_at_latest: Mapped[bool] = mapped_column(default=False)
    # The very next law in the chain and what it did, even if it was repealed.
    next_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), index=True
    )
    next_step: Mapped[Step | None] = mapped_column(Enum(Step, native_enum=False, length=32))
    basis: Mapped[Basis] = mapped_column(Enum(Basis, native_enum=False, length=16))
    # A role, never a name.
    confirmed_by: Mapped[str | None] = mapped_column(String(64))
    confirmed_on: Mapped[date | None] = mapped_column(Date)

    extended_by: Mapped[Decision | None] = relationship(foreign_keys=extended_by_id, lazy="joined")
    followed_by: Mapped[Decision | None] = relationship(foreign_keys=followed_by_id, lazy="joined")

    @property
    def quote_shown(self) -> str | None:
        """Never words that are no longer there."""
        return None if self.summary_changed else self.quote

    @property
    def source(self) -> str:
        """Which text says so."""
        return "law" if self.law_url else "summary" if self.quote else "title"


class OfficialStatus(Base):
    """What an entry in the Knesset's list of laws says about a law of ours. One bill can create
    several laws, each with an entry of its own. See app/official_status.py."""

    __tablename__ = "official_statuses"

    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True)
    # The feed's ids of the law and of its status, and the status in its words.
    entry_id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    status_id: Mapped[int] = mapped_column(Integer)
    words: Mapped[str] = mapped_column(Text)
    finish_date: Mapped[date | None] = mapped_column(Date)


class StatusRead(Base):
    """When the statuses were read, saved together with them."""

    __tablename__ = "status_reads"

    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)


class Person(Base):
    """Someone in the Knesset or the government, now or in the past. Who of them could vote and
    who has a page is in app/people.py: ministers who were never members are here too."""

    __tablename__ = "people"

    # The database also has people.gender, on purpose, though nothing uses it. `alembic revision
    # --autogenerate` offers to drop it: leave that line out until the owner has decided.

    # The feed's person id.
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    first_name: Mapped[str] = mapped_column(String(128))
    last_name: Mapped[str] = mapped_column(String(128))
    # Both in order of time.
    service: Mapped[list[ServicePeriod]] = relationship(
        cascade="all, delete-orphan", order_by="ServicePeriod.start_date", lazy="selectin"
    )
    factions: Mapped[list[FactionMembership]] = relationship(
        cascade="all, delete-orphan",
        order_by="FactionMembership.start_date, FactionMembership.end_date",
        lazy="selectin",
    )


class ServicePeriod(Base):
    """When someone was a member of the Knesset: Israeli days, both ends included."""

    __tablename__ = "service_periods"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    legislator_id: Mapped[int] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class FactionMembership(Base):
    """Which faction a member belonged to: Israeli days, both ends included."""

    __tablename__ = "faction_memberships"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    legislator_id: Mapped[int] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    # The Knesset. Each one gives its factions new ids.
    term: Mapped[int] = mapped_column(Integer)
    # The feed's id. It survives a change of name.
    faction_id: Mapped[int] = mapped_column(Integer)
    faction_name: Mapped[str] = mapped_column(String(255))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class RoleKind(str, enum.Enum):
    """In the order of display."""

    prime_minister = "prime_minister"
    alternate_prime_minister = "alternate_prime_minister"
    acting_prime_minister = "acting_prime_minister"
    deputy_prime_minister = "deputy_prime_minister"
    minister = "minister"
    deputy_minister = "deputy_minister"
    speaker = "speaker"
    acting_speaker = "acting_speaker"
    deputy_speaker = "deputy_speaker"
    opposition_head = "opposition_head"
    coalition_chair = "coalition_chair"
    faction_chair = "faction_chair"
    committee_chair = "committee_chair"
    committee_member = "committee_member"
    committee_substitute = "committee_substitute"
    committee_observer = "committee_observer"


class Committee(Base):
    __tablename__ = "committees"

    # The feed's id. Each Knesset has new ones.
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text)
    term: Mapped[int] = mapped_column(SmallInteger)
    # The feed's words for its type.
    kind: Mapped[str] = mapped_column(String(64))
    # The committee that a subcommittee belongs to.
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("committees.id"))
    # Two, since the way from a role to its committee counts as the first.
    parent: Mapped[Committee | None] = relationship(remote_side=id, lazy="joined", join_depth=2)


class EarlierService(Base):
    """When a member served before the covered Knessets, for their page. Apart from
    `service_periods`, which every import of the votes writes anew and which says who could vote."""

    __tablename__ = "earlier_service"
    __table_args__ = (CheckConstraint("end_date < '9999-12-31'", name="it_ended"),)

    # The feed's id of the row.
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    # The Knesset. Null in rows from before it was stored, until they are read again.
    term: Mapped[int | None] = mapped_column(SmallInteger)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class EarlierFaction(Base):
    """Which faction a member belonged to before the covered Knessets, by its name of that time.
    Apart from `faction_memberships`, like the service."""

    __tablename__ = "earlier_factions"
    __table_args__ = (CheckConstraint("end_date < '9999-12-31'", name="it_ended"),)

    # The feed's id of the row.
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    term: Mapped[int] = mapped_column(SmallInteger)
    faction_id: Mapped[int] = mapped_column(Integer)
    faction_name: Mapped[str] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class RoleRead(Base):
    """When the roles were read, saved together with them. Not in `sync_runs`, since they can be
    read without the rest, and that isn't a daily check."""

    __tablename__ = "role_reads"

    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    # Those from before the covered Knessets, which are read apart and less often.
    older: Mapped[bool] = mapped_column(Boolean, default=False)


class Ministry(Base):
    """One of ours, across governments. The feed gives a ministry a new id in each."""

    __tablename__ = "ministries"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    # Its latest name.
    name: Mapped[str] = mapped_column(Text)


class MinistryId(Base):
    """The feed's id of a ministry in one government."""

    __tablename__ = "ministry_ids"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    ministry_id: Mapped[int] = mapped_column(ForeignKey("ministries.id"), index=True)
    name: Mapped[str] = mapped_column(Text)
    ministry: Mapped[Ministry] = relationship(lazy="joined")


_IN_GOVERNMENT = "kind IN ('minister', 'deputy_minister') OR kind LIKE '%prime_minister'"


class Role(Base):
    """One role that someone held, as the feed's row says. See app/roles.py."""

    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("start_date <= end_date", name="in_order"),
        CheckConstraint("(kind LIKE 'committee_%') = (committee_id IS NOT NULL)", name="committee_of_its_roles"),
        CheckConstraint(f"ministry_id IS NULL OR {_IN_GOVERNMENT}", name="ministry_of_its_roles"),
        # A minister without portfolio has none.
        CheckConstraint(f"NOT ({_IN_GOVERNMENT}) OR ministry_id IS NOT NULL OR title LIKE '%בלי תיק%'",
                        name="minister_has_ministry"),
        CheckConstraint("faction_id IS NULL OR kind = 'faction_chair'", name="faction_of_its_chair"),
        # Else a forgotten end would make someone a minister of today.
        CheckConstraint("term >= 25 OR end_date < '9999-12-31'", name="earlier_ones_ended"),
    )

    # The feed's row id.
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=False)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"), index=True)
    kind: Mapped[RoleKind] = mapped_column(
        Enum(RoleKind, native_enum=False, length=32, create_constraint=True, name="known_kind"))
    title: Mapped[str] = mapped_column(Text)
    term: Mapped[int] = mapped_column(SmallInteger)
    government: Mapped[int | None] = mapped_column(SmallInteger)
    committee_id: Mapped[int | None] = mapped_column(ForeignKey("committees.id"), index=True)
    ministry_id: Mapped[int | None] = mapped_column(ForeignKey("ministry_ids.id"), index=True)
    # Standing in for a minister, which is never shown as being the minister.
    acting: Mapped[bool] = mapped_column()
    faction_id: Mapped[int | None] = mapped_column(Integer)
    # The feed's, since faction_memberships has only those of the covered Knessets.
    faction_name: Mapped[str | None] = mapped_column(Text)
    # Israeli days, both ends included. date.max while it runs.
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)

    person: Mapped[Person] = relationship(lazy="joined")
    committee: Mapped[Committee | None] = relationship(lazy="joined")
    feed_ministry: Mapped[MinistryId | None] = relationship(lazy="joined")


class VoteMethod(str, enum.Enum):
    electronic = "electronic"
    roll_call = "roll_call"
    show_of_hands = "show_of_hands"  # never recorded by name


class VoteResult(str, enum.Enum):
    in_favour = "for"
    against = "against"
    abstained = "abstained"
    present = "present"


def _values(kind: type[enum.Enum]) -> list[str]:
    return [member.value for member in kind]


class FinalVote(Base):
    """The vote that passed a law. Totals are counted from `records`, never stored."""

    __tablename__ = "final_votes"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), unique=True
    )
    # The feed's vote id.
    external_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    voted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # When the feed last changed the vote, as it said when the members' results were read.
    feed_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    method: Mapped[VoteMethod] = mapped_column(
        Enum(VoteMethod, native_enum=False, length=16, values_callable=_values)
    )

    decision: Mapped[Decision] = relationship(back_populates="final_vote")
    records: Mapped[list[VoteRecord]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class VoteRecord(Base):
    __tablename__ = "vote_records"

    vote_id: Mapped[int] = mapped_column(
        ForeignKey("final_votes.id", ondelete="CASCADE"), primary_key=True
    )
    legislator_id: Mapped[int] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    result: Mapped[VoteResult] = mapped_column(
        Enum(VoteResult, native_enum=False, length=16, values_callable=_values)
    )


class KnessetSession(Base):
    """When the plenum sat, as the feed gives it: Israeli days, both ends included.

    The feed joins the winter and summer sittings, so the spring recess between
    them is not known.
    """

    __tablename__ = "knesset_sessions"
    __table_args__ = (UniqueConstraint("term", "number"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    term: Mapped[int] = mapped_column(Integer)
    number: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    # Null while it is still running.
    end_date: Mapped[date | None] = mapped_column(Date)


class BillCounts(Base):
    """How many private bills one Knesset had. Only passed bills are stored as
    laws, so these are counts, each with the feed query it came from."""

    __tablename__ = "bill_counts"

    term: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    submitted: Mapped[int] = mapped_column(Integer)
    passed: Mapped[int] = mapped_column(Integer)
    # Bills with a merge record. Not the Knesset's own number of merged bills, so
    # don't publish it as that: one of the 25th's 261 doesn't have the status "merged" (122).
    merged: Mapped[int] = mapped_column(Integer)
    # Those merged into a bill that passed, directly or through others.
    merged_into_passed: Mapped[int] = mapped_column(Integer)
    source_url: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PictureFile(Base):
    """The bytes of one picture, in WebP. Read one at a time by its address, and by nothing else."""

    __tablename__ = "picture_files"

    # The start of the SHA-256 of the bytes.
    tag: Mapped[str] = mapped_column(String(32), primary_key=True)
    body: Mapped[bytes] = mapped_column(LargeBinary)
    logo: Mapped[bool] = mapped_column(Boolean)


class Picture(Base):
    """A member's photo or a party's logo, and whose work it is. Only scripts/pictures.py writes them."""

    __tablename__ = "pictures"
    __table_args__ = (
        CheckConstraint("(person_id IS NULL) <> (party IS NULL)", name="a_person_or_a_party"),
        UniqueConstraint("party", "place"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    # Without a link, so that a sync which adds the person anew doesn't lose the photo.
    person_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    # app/parties.py. A joint list has several logos, side by side in the order of `place`.
    party: Mapped[str | None] = mapped_column(String(32))
    place: Mapped[int] = mapped_column(SmallInteger, default=0)
    tag: Mapped[str] = mapped_column(ForeignKey("picture_files.tag"))
    # For lists. Only of a photo.
    small_tag: Mapped[str | None] = mapped_column(ForeignKey("picture_files.tag"))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    # Empty: the source doesn't give a name, and the licence doesn't ask for it.
    author: Mapped[str] = mapped_column(String(255))
    # Also "לפני 2020". Null: unknown.
    year: Mapped[str | None] = mapped_column(String(32))
    # app/pictures.py
    licence: Mapped[str] = mapped_column(String(32))
    # The number of its page on Wikimedia Commons, and of the file we made ours from.
    page: Mapped[int] = mapped_column(BigInteger)
    source_sha256: Mapped[str] = mapped_column(String(64))
    read_on: Mapped[date] = mapped_column(Date)


class DataVersion(Base):
    """Changes with the data, in the same transaction. Only the triggers of migration 0019 write it:
    a row for each connection that wrote, so that no writer waits for another one."""

    __tablename__ = "data_version"

    writer: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    value: Mapped[uuid.UUID]
