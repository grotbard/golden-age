from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .axes import AXES_BY_KEY
from .models import RepealBasis


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(_Orm):
    id: int
    email: str
    full_name: str
    picture_url: str | None


class Position(BaseModel):
    position: int = Field(ge=-2, le=2)
    importance: int = Field(ge=0, le=2)


class ProfileIn(BaseModel):
    positions: dict[str, Position]
    # Political views are sensitive data: saving needs an explicit yes.
    consent: bool

    @field_validator("positions")
    @classmethod
    def _known_axes(cls, value: dict[str, Position]) -> dict[str, Position]:
        unknown = value.keys() - AXES_BY_KEY.keys()
        if unknown:
            raise ValueError(f"unknown axes: {sorted(unknown)}")
        return value


class ProfileOut(_Orm):
    positions: dict[str, Position]
    origin: str
    updated_at: datetime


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
    basis: RepealBasis
    source_url: str
    # The law that repealed it.
    repealing: LawRef


class RepealedOut(_Orm):
    """What a law repealed."""

    effective_on: date
    basis: RepealBasis
    decision: LawRef


class DecisionListItem(_Orm):
    id: int
    title: str
    term: int | None
    committee: str | None
    published_at: datetime | None
    analyzed_at: datetime | None
    tags: list[TagSummary]
    repeal: RepealOut | None
    repeals: list[RepealedOut]


class DecisionDetail(DecisionListItem):
    tags: list[TagOut]
    plain_summary: str | None
    initiative: str | None
    official_summary: str | None
    source_url: str
    documents: list[dict]
    analysis_model: str | None
    analysis_partial: bool
