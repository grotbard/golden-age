from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .axes import AXES_BY_KEY
from .models import DecisionSource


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


class DecisionListItem(_Orm):
    id: int
    source: DecisionSource
    title: str
    plain_summary: str | None
    committee: str | None
    initiative: str | None
    published_at: datetime | None
    analyzed_at: datetime | None
    tags: list[TagOut]


class DecisionDetail(DecisionListItem):
    official_summary: str | None
    source_url: str
    documents: list[dict]
    analysis_model: str | None
