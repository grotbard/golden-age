from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from .axes import AXES_BY_KEY
from .domains import Domain
from .our_topics import OurTopic
from .models import Basis, ConsentKind, Effect, RoleKind, Scope, Step, Validity, VoteMethod, VoteResult
from .official_status import Status
from .score import Lean


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CitizenOut(_Orm):
    id: int
    email: str | None
    full_name: str


class Position(BaseModel):
    position: int = Field(ge=-2, le=2)
    importance: int = Field(ge=0, le=2)


class ProfileIn(BaseModel):
    positions: dict[str, Position]
    # Political views are sensitive data: saving needs an explicit yes.
    consent: bool
    # Of the text that was on the screen.
    consent_version: str
    # Of the saved answers that these replace. Null: there were none.
    revision: UUID | None

    @field_validator("positions")
    @classmethod
    def _known_axes(cls, value: dict[str, Position]) -> dict[str, Position]:
        unknown = value.keys() - AXES_BY_KEY.keys()
        if unknown:
            raise ValueError(f"unknown axes: {sorted(unknown)}")
        return value


class ProfileOut(_Orm):
    # Null: they are kept, but can't be read any more.
    positions: dict[str, Position] | None
    revision: UUID
    updated_at: datetime
    # The text they agreed to. A save sends it again, so a text that changed meanwhile is refused.
    consent_version: str | None
    # The text has changed since they agreed.
    ask_again: bool


class ConsentTextOut(BaseModel):
    version: str
    statement: str
    notice: list[str]


class ConsentOut(_Orm):
    kind: ConsentKind
    version: str
    given_at: datetime
    withdrawn_at: datetime | None


class EverythingOut(BaseModel):
    """All that is kept about a citizen."""

    email: str | None
    full_name: str
    phone: str | None
    joined_at: datetime
    signs_in_with_google: bool
    answers: ProfileOut | None
    consents: list[ConsentOut]


class TagOut(_Orm):
    axis: str
    direction: int
    explanation: str
    quote: str


class TagSummary(_Orm):
    """What a verdict needs; the evidence comes with the law itself."""

    axis: str
    direction: int


class LawRef(_Orm):
    id: int
    title: str
    published_at: datetime | None


class RepealOut(_Orm):
    """How a law was repealed."""

    effective_on: date
    basis: Basis
    source_url: str
    # The repealed law had not come into force yet.
    before_start: bool
    # The law that repealed it.
    repealing: LawRef


class RepealedOut(_Orm):
    """What a law repealed."""

    effective_on: date
    basis: Basis
    decision: LawRef


class RulingOut(_Orm):
    """What the High Court ruled on a law."""

    case_number: str
    ruled_on: date
    effect: Effect
    source_url: str
    basis: Basis


class ValidityOut(_Orm):
    """Until when a law, or part of it, was set."""

    scope: Scope
    # Null: no date is stated, only that it is temporary.
    valid_until: date | None
    # It can end before that date.
    at_latest: bool
    # Which text says so, and where the published law is if that is the one.
    source: Literal["summary", "title", "law"]
    law_url: str | None
    # The quote is gone from the summary, and nobody has read the new one. So this is from the previous one.
    summary_changed: bool
    basis: Basis
    # The last known extension. Its date is null when its summary states none.
    extended_by: LawRef | None
    extended_until: date | None
    # The last step: the law that made it permanent or replaced it, and the new end, if stated.
    followed_by: LawRef | None
    outcome: Step | None
    followed_until: date | None
    followed_at_latest: bool
    # The very next law and what it did, even if it was repealed. The browser
    # follows these to count a chain of laws once.
    next_id: int | None
    next_step: Step | None


class ValidityDetail(ValidityOut):
    quote: str | None = Field(validation_alias="quote_shown")
    # The end the summary states, when it isn't the published law's.
    summary_until: date | None


class DecisionListItem(_Orm):
    id: int
    title: str
    term: int | None
    committee: str | None
    published_at: datetime | None
    analyzed_at: datetime | None
    tags: list[TagSummary]
    # Its side, or why it has none. Left out of the list when there is no official summary.
    lean: Lean
    # From -1 (left) to 1 (right), and 0 only when no direction was found. Null without one number.
    score: float | None
    # The areas in which it goes to the other side, but less strongly.
    against: list[str]
    # What it is about: by a person, else by the Knesset. Has nothing to do with `tags`, which
    # move the visitor's result.
    domains: list[Domain]
    domains_by: Literal["person", "knesset", "ai"] | None
    # Topics that only we give, from a list kept by hand. Apart from `domains`.
    our_topics: list[OurTopic] = []
    # Its page has an explanation of ours, because there is no official summary.
    explained: bool = False
    repeal: RepealOut | None
    repeals: list[RepealedOut]
    rulings: list[RulingOut]
    # Null unless the law, or part of it, is known to be temporary.
    validity: ValidityOut | None
    # New, and nobody has checked whether it repeals another law or is temporary.
    awaiting_check: bool
    # Gone from the Knesset's feed.
    missing: bool = Field(validation_alias="missing_since")
    # A law with this one's name plus "(ביטול)", until someone checks it. The name proves no repeal.
    maybe_repealed_by: LawRef | None
    # Its analysis was of an older summary.
    analysis_removed: bool

    @field_validator("missing", mode="before")
    @classmethod
    def _missing(cls, value: datetime | None) -> bool:
        return value is not None

    @field_validator("validity", mode="before")
    @classmethod
    def _temporary(cls, value: Validity | None) -> Validity | None:
        return value if value and value.scope is not Scope.none else None


class OfficialStatusOut(BaseModel):
    """What the Knesset's own list of laws says became of an older law."""

    status: Status
    # Only of an expired one, if the list has it.
    ended_on: date | None
    # The Israeli day on which we read it.
    read_on: date


class PublishedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year: int
    url: str


class ExplanationOut(BaseModel):
    """Ours, by AI. Never an official summary."""

    model_config = ConfigDict(from_attributes=True)

    said: str
    since: str
    # `since` says what is left of the law, not what changed in it.
    what_is_left: bool
    sources: list[PublishedOut]
    checked_on: date


class DecisionDetail(DecisionListItem):
    validity: ValidityDetail | None
    tags: list[TagOut]
    plain_summary: str | None
    initiative: str | None
    official_summary: str | None
    source_url: str
    documents: list[dict]
    analysis_model: str | None
    analysis_partial: bool
    # Words of the AI that we corrected, and the axes of its tags that we left out.
    text_corrected: bool = False
    left_out_axes: list[str] = []
    # Null for the covered Knessets, for amendments, and where the list says nothing clear.
    official_status: OfficialStatusOut | None = None
    # Why it has our own topic.
    our_topic_reason: str | None = None
    our_explanation: ExplanationOut | None = None


class Period(BaseModel):
    start: date
    # Null while it is still running.
    end: date | None


class FactionPeriod(Period):
    id: int
    term: int
    name: str
    # The name on its label (app/parties.py).
    party: str


class PhotoOut(BaseModel):
    """A picture and whose work it is. We made it smaller."""

    address: str
    author: str | None
    year: str | None
    licence: str
    licence_url: str | None
    source: str


class LogoOut(PhotoOut):
    width: int
    height: int


class PartyOut(BaseModel):
    name: str
    logos: list[LogoOut]


class VoteTotals(BaseModel):
    """Counted from the list it is sent with."""

    in_favour: int = Field(serialization_alias="for")
    against: int
    abstained: int
    present: int
    recorded: int


class MemberVote(BaseModel):
    id: int
    name: str
    # Null: a member that day, but not recorded in this vote.
    result: VoteResult | None
    # The faction left for this one on the day of the vote.
    left_faction: str | None


class FactionVotes(BaseModel):
    id: int | None
    name: str | None
    members: list[MemberVote]


class PersonName(BaseModel):
    id: int
    name: str


class FinalVoteOut(BaseModel):
    date: date
    method: VoteMethod
    # Null when the vote was not recorded by name.
    totals: VoteTotals | None
    factions: list[FactionVotes]
    # Service began or ended that day and no vote is recorded: the feed has no
    # hours, so whether they could have voted is unknown.
    replaced: list[PersonName]


class LawVoteOut(BaseModel):
    # Null when the feed was never searched, so nothing can be said.
    checked_at: datetime | None
    vote: FinalVoteOut | None


class Named(BaseModel):
    """A committee or a ministry, by the id of its page."""

    id: int
    name: str


# An id in an address. The database has no larger numbers.
PathId = Annotated[int, Path(le=2**63 - 1, ge=-(2**63))]


class MaybePage(BaseModel):
    """A committee or a ministry. No id: those of the Knessets before the covered ones have no page."""

    id: int | None
    name: str


class CommitteeRef(MaybePage):
    # The committee that a subcommittee belongs to.
    parent: str | None


class MainRole(BaseModel):
    kind: RoleKind
    title: str
    # The committee or the ministry.
    at: str | None


class RolePeriod(Period):
    # The role may have started before `start`, which is only the first day we have.
    maybe_earlier: bool
    # `end` is only the latest day on which it can have ended.
    at_the_latest: bool


class RoleOut(RolePeriod):
    kind: RoleKind
    title: str
    acting: bool
    term: int
    government: int | None
    committee: CommitteeRef | None
    ministry: MaybePage | None
    faction: str | None
    # Ended before the Knessets we cover.
    older: bool


class Holder(RolePeriod):
    """Who held a role in a committee or a ministry."""

    person_id: int
    name: str
    # Whether there is a page about them: ministers who were never members have none.
    is_member: bool
    kind: RoleKind
    title: str
    acting: bool
    government: int | None


class CommitteeOut(BaseModel):
    id: int
    name: str
    term: int
    parent: Named | None
    subcommittees: list[Named]
    holders: list[Holder]
    checked_on: date | None


class Gap(BaseModel):
    start: date
    end: date
    # The gap may have started earlier: the feed's own end of the role before it is too late.
    at_the_latest: bool


class MinistryOut(BaseModel):
    id: int
    name: str
    # The ministry that has its field today, for one without a minister.
    field_moved_to: Named | None
    holders: list[Holder]
    # Over a week in which nobody was its minister, by the feed.
    gaps: list[Gap]
    checked_on: date | None


class MinisterOutside(BaseModel):
    """Is in the government now, and wasn't a member in the covered Knessets."""

    # Null for someone who was never a member, and has no page.
    id: int | None
    name: str
    titles: list[str]


class LegislatorListItem(BaseModel):
    id: int
    first_name: str
    last_name: str
    factions: list[FactionPeriod]
    # The first of what they do now, if anything beyond being a member.
    role: MainRole | None = None
    # All they hold in the government now, also as a deputy minister.
    government_titles: list[str] = []
    in_government: bool = False
    # Those they are on now, by id.
    committees: list[int] = []
    # The address of a small photo. Only the address: the picture is asked for when it comes into view.
    small_photo: str | None = None
    # The year of the photo, as it is written in its credit.
    photo_year: str | None = None


class InKnesset(BaseModel):
    term: int
    # By the names of that time, the first one first.
    factions: list[str]


class AnyMember(BaseModel):
    """One of everyone since the first Knesset. Little of each, since there are over a thousand."""

    id: int
    first_name: str
    last_name: str
    # The latest first.
    knessets: list[InKnesset]
    # As in LegislatorListItem.
    small_photo: str | None = None
    photo_year: str | None = None


class ShownRole(BaseModel):
    title: str
    start: date
    end: date
    at_the_latest: bool
    # If the data has another one: its name, or "" if we show none.
    ministry: str | None
    # Only if the data has another one.
    government: int | None


class CorrectedRole(BaseModel):
    """A role in the Knesset's data that we show otherwise."""

    name: str
    # As the Knesset's data has it. No end: it has none.
    title: str
    start: date
    end: date | None
    # Only where we show another one, or none.
    ministry: str | None
    government: int | None
    # What we show. Null if the role isn't shown.
    shown: ShownRole | None
    source: str
    # Of the government's own site or of Wikipedia.
    source_url: str | None


class CorrectedName(BaseModel):
    wrong: str
    right: str
    source: str


class CorrectionsOut(BaseModel):
    """Everything that we show otherwise than the Knesset's data."""

    # The latest first.
    roles: list[CorrectedRole]
    # Spelling, wherever it appears in a title.
    titles: list[CorrectedName]
    ministries: list[CorrectedName]


class LawVoteItem(BaseModel):
    law_id: int
    title: str
    date: date
    result: VoteResult | None


class LegislatorOut(LegislatorListItem):
    photo: PhotoOut | None = None
    # In the order of display.
    roles: list[RoleOut] = []
    # The Israeli day on which the roles were last compared with the Knesset's.
    checked_on: date | None = None
    # The same for those from before the covered Knessets, which are read less often.
    older_checked_on: date | None = None
    # Whether they were a member in the Knessets whose votes we have.
    covered: bool
    # With what was before the covered Knessets, once that was read.
    service: list[Period]
    totals: VoteTotals
    # Every final vote recorded by name while they served, newest first.
    votes: list[LawVoteItem]
    # Votes on the day their service began or ended, without a record of them.
    replaced: list[LawVoteItem]


class CoverageOut(BaseModel):
    laws: int
    without_summary: int
    # The first Knesset in which most laws have one.
    summaries_since_term: int | None


class CheckedOut(BaseModel):
    """When our laws were last compared with the Knesset's. Null before the first time."""

    at: datetime | None
    # Too long ago, so new laws may be missing.
    stale: bool


class Measure(BaseModel):
    """One number of the trends page: a set of laws, and nothing counted apart from it."""

    key: str
    label: str
    # The heading of the list behind the number.
    list_title: str = ""
    # Said at the top of the list, when its title isn't enough.
    list_about: str | None = None
    # Law ids, newest first. Null only for bills that never became laws.
    laws: list[int] | None
    # Theirs comes from the feed, so it is stored with the query behind it.
    stored_count: int | None = Field(default=None, exclude=True)
    source_url: str | None = None

    @computed_field
    @property
    def count(self) -> int:
        return self.stored_count if self.laws is None else len(self.laws)

    @model_validator(mode="after")
    def _one_source(self):
        if (self.laws is None) != (self.stored_count is not None and self.source_url is not None):
            raise ValueError(f"{self.key}: either laws, or a stored count with its source")
        return self


class Month(BaseModel):
    """What the pace chart draws besides the number."""

    # The Knesset at the end of the month.
    term: int
    # Not over on the day of the data.
    partial: bool
    # How much of it falls in a recess between two sessions.
    recess: Literal["whole", "part"] | None


class Bar(Measure):
    # The bars the headline talks about.
    highlight: bool = False
    remark: str | None = None
    month: Month | None = None


class ListLink(BaseModel):
    """A number inside a sentence, linked to its list."""

    list: str
    text: str


Sentence = list[str | ListLink]


class Chart(BaseModel):
    key: str
    title: str
    # Above the chart.
    definition: Sentence
    period: str
    # Said first below the chart, when AI made the groups and people haven't confirmed them all.
    by_ai: str | None = None
    bars: list[Bar]
    # The long recesses, only for months.
    recesses: list[Period] = []
    # Below it: the limits of the data.
    notes: list[Sentence]
    # Lists linked from the sentences only.
    lists: list[Measure] = []


class TrendsOut(BaseModel):
    # The day the votes were last read. Null, with no charts, before the imports ran.
    as_of: date | None
    # The day of the final vote, by law id.
    voted_on: dict[int, date]
    charts: list[Chart]
