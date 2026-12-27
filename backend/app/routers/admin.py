"""Adding laws by hand, and saying what a law is about. For whoever has the admin key."""

import re
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request, Response, Security
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.security import APIKeyHeader
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers
from starlette.routing import Match

from ..covered import FIRST_COVERED_TERM
from ..db import get_db
from ..domains import MOST_DOMAINS, Domain
from ..knesset import one_at_a_time, published_at
from ..models import ALSO_UNCONFIRMED, Basis, Decision, DecisionDomain, DecisionSource
from ..security import ADMIN_KEY, check_admin_key, refusal
from ..votes import israeli_day

BILL = re.compile(r"[1-9][0-9]{0,8}")
FOUNDED = date(1948, 5, 14)
_ADDRESS = re.compile(r"https://([a-z0-9-]+\.)*knesset\.gov\.il([/?#][^\s\\\x00-\x1f\x7f]*)?", re.IGNORECASE)


def _problem(error: dict, fields: list[str]) -> dict:
    """What is wrong, without repeating anything that was sent: it could be the key by mistake."""
    kind, where = error["type"], [str(part) for part in error["loc"][1:]]
    if kind == "json_invalid":
        return {"field": None, "message": "The body isn't valid JSON."}
    if kind == "extra_forbidden":
        return {"field": None, "message": "There is a field that isn't known.", "allowed": fields}
    problem = {"field": ".".join(where) or None, "message": error["msg"].removeprefix("Value error, ")}
    if kind == "missing":
        problem["message"] = "This is required."
    if kind == "enum":
        problem |= {"message": "This tag isn't known.", "allowed": [domain.value for domain in Domain]}
    return problem


def _invalid(problems: list[dict]):
    return refusal(422, "invalid_request", "Nothing was saved: the request isn't valid.", problems=problems)


class AdminRoute(APIRoute):
    """Checks the key before anything of the request is read, and gives errors their one form."""

    def get_route_handler(self) -> Callable:
        handle = super().get_route_handler()
        fields = list(self.body_field.type_.model_fields) if self.body_field else []

        async def with_key(request: Request) -> Response:
            check_admin_key(request)
            try:
                return await handle(request)
            except RequestValidationError as exc:
                raise _invalid([_problem(error, fields) for error in exc.errors()]) from None

        return with_key


# Every route here needs the key. The dependency only shows the header in the API's documentation.
router = APIRouter(
    prefix="/api/laws", tags=["admin"], route_class=AdminRoute,
    dependencies=[Security(APIKeyHeader(name=ADMIN_KEY, auto_error=False))],
    responses={
        401: {"description": "The key is missing or wrong"},
        429: {"description": "Too many wrong keys"},
        503: {"description": "The server has no key, so these routes are off"},
    },
)


def is_admin(scope: dict) -> bool:
    """Whether a request, or a browser's question before one, is for a route of this file."""
    if scope["type"] != "http":
        return False
    if scope["method"] == "OPTIONS":
        scope = scope | {"method": Headers(scope=scope).get("access-control-request-method", "")}
    return any(route.matches(scope)[0] is Match.FULL for route in router.routes)


def _clean(value: str) -> str:
    # A zero character, or half of a character that JSON writes in two parts.
    if any(c == "\x00" or "\ud800" <= c <= "\udfff" for c in value):
        raise ValueError("This has a character that can't be saved.")
    return value.strip()


def _bill(value: str) -> str:
    if not BILL.fullmatch(value):
        raise ValueError('This isn\'t a bill number of the Knesset, such as "2207654".')
    return value


def _knesset_address(value: str) -> str:
    if not _ADDRESS.fullmatch(value) or urlsplit(value).hostname is None:
        raise ValueError("This must be an https address on knesset.gov.il.")
    return value


def _day(value: object) -> date:
    try:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        day = date.fromisoformat(value)
    except ValueError:
        raise ValueError("This must be a date that exists, as YYYY-MM-DD.") from None
    if not FOUNDED <= day <= israeli_day(datetime.now(timezone.utc)):
        raise ValueError(f"This must be from {FOUNDED} to today.")
    return day


def _no_repeats(value: list[Domain]) -> list[Domain]:
    if len(set(value)) < len(value):
        raise ValueError("A tag is there more than once.")
    return value


Text = Annotated[str, AfterValidator(_clean)]
Domains = Annotated[
    list[Domain], Field(
        min_length=1, max_length=MOST_DOMAINS,
        description="What the law is about: " + "; ".join(f"`{d.value}` ({d.description})" for d in Domain),
    ), AfterValidator(_no_repeats),
]


class DomainsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domains: Domains


class LawIn(DomainsIn):
    external_id: Annotated[str, AfterValidator(_bill)] = Field(description="The Knesset's number of the bill")
    title: Annotated[Text, Field(max_length=2000), AfterValidator(lambda title: title or _empty())]
    term: Annotated[int, Field(strict=True, ge=1, description="The Knesset that passed it")]
    source_url: Annotated[str, Field(max_length=2000), AfterValidator(_knesset_address)]
    official_summary: Annotated[Text, Field(max_length=100_000)] | None = None
    published_at: Annotated[date, BeforeValidator(_day)] | None = Field(None, description="The day in Israel")
    committee: Annotated[Text, Field(max_length=255)] | None = None
    domains_by: Literal["person", "ai"] = Field(
        "person", description="Who chose the tags. Those of a person come before the Knesset's own subjects; those of AI after")


def _empty():
    raise ValueError("This is empty.")


class LawOut(BaseModel):
    id: int
    external_id: str
    title: str
    term: int | None
    source_url: str
    official_summary: str | None
    # The day in Israel.
    published_at: date | None
    committee: str | None
    domains: list[Domain]
    # Who chose these tags.
    domains_by: Literal["person", "ai"]
    # False until the Knesset's feed has the law. Until then the site shows it nowhere.
    confirmed: bool


def _out(law: Decision, domains: list[Domain], by: str) -> LawOut:
    return LawOut(
        **{name: getattr(law, name) for name in (
            "id", "external_id", "title", "term", "source_url", "official_summary", "committee", "confirmed")},
        published_at=law.published_at and israeli_day(law.published_at),
        domains=[domain for domain in Domain if domain in domains],
        domains_by=by,
    )


def _one_law(bill: str):
    return (
        select(Decision).where(Decision.source == DecisionSource.knesset_law, Decision.external_id == bill)
        .execution_options(**ALSO_UNCONFIRMED)
    )


async def _locked(db: AsyncSession, bill: str) -> Decision:
    """The law, which nothing else can change until we finish."""
    law = await db.scalar(_one_law(bill).with_for_update(of=Decision)) if BILL.fullmatch(bill) else None
    if law is None:
        raise refusal(404, "law_not_found", "We don't have a law with this bill number.")
    return law


def _exists(law: Decision):
    return refusal(
        409, "law_exists", "We already have a law with this bill number. Nothing was changed.",
        id=law.id, external_id=law.external_id, confirmed=law.confirmed,
    )


@router.post("", status_code=201, response_model=LawOut, responses={409: {"description": "We have this bill"}})
async def add_law(body: LawIn, db: AsyncSession = Depends(get_db)):
    """Store a new law. The site doesn't show it until the Knesset's feed has it too. Then
    everything about it comes from the feed, and its tags stay."""
    newest = await db.scalar(select(func.max(Decision.term)).where(Decision.source == DecisionSource.knesset_law))
    last = max(newest or 0, FIRST_COVERED_TERM) + 1
    if body.term > last:
        raise _invalid([{"field": "term", "message": f"This must be from 1 to {last}."}])
    await one_at_a_time(db)
    if law := await db.scalar(_one_law(body.external_id)):
        raise _exists(law)
    law = Decision(
        source=DecisionSource.knesset_law, confirmed=False, found_at=datetime.now(timezone.utc),
        external_id=body.external_id, title=body.title, term=body.term, source_url=body.source_url,
        official_summary=body.official_summary or None, committee=body.committee or None,
        published_at=published_at(f"{body.published_at}T00:00:00+00:00") if body.published_at else None,
        domain_rows=[DecisionDomain(domain=domain, basis=Basis(body.domains_by)) for domain in body.domains],
    )
    db.add(law)
    try:
        await db.commit()
    except IntegrityError:
        # Someone else saved it at the same moment.
        await db.rollback()
        if law := await db.scalar(_one_law(body.external_id)):
            raise _exists(law) from None
        raise
    return _out(law, body.domains, body.domains_by)


@router.put("/by-bill/{external_id}/domains", response_model=LawOut, responses={404: {"description": "We don't have it"}})
async def set_domains(external_id: str, body: DomainsIn, db: AsyncSession = Depends(get_db)):
    """Set the tags of a law of any Knesset, also of one that isn't confirmed yet. They replace the old ones."""
    law = await _locked(db, external_id)
    await db.execute(delete(DecisionDomain).where(DecisionDomain.decision_id == law.id))
    db.add_all(DecisionDomain(decision_id=law.id, domain=domain, basis=Basis.person) for domain in body.domains)
    await db.commit()
    return _out(law, body.domains, "person")


@router.delete("/by-bill/{external_id}", status_code=204, responses={
    404: {"description": "We don't have it"}, 409: {"description": "It is confirmed"}})
async def remove_law(external_id: str, db: AsyncSession = Depends(get_db)) -> Response:
    """Remove a law that was added by mistake. One that came from the feed is never deleted."""
    law = await _locked(db, external_id)
    if law.confirmed:
        raise refusal(409, "law_confirmed", "The Knesset's feed has this law, so it can't be removed.")
    await db.execute(delete(Decision).where(Decision.id == law.id))
    await db.commit()
    return Response(status_code=204)
