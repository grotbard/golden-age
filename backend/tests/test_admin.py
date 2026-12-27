"""Adding laws by hand and setting their tags, with the admin key."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app import models, security
from app.configuration import settings
from app.db import get_db_handler
from app.domains import Domain
from app.models import ALSO_UNCONFIRMED, Basis, Decision, DecisionDomain, DecisionSubject
from app.routers import admin
from app.tagging import Accepted, LawAnalysis, apply_analysis
from app.votes import israeli_day
from scripts.sync import lines
from scripts.tag import laws_to_analyse

from .test_older_laws import next_day
from .test_sync import LAWS, feed, lists  # noqa: F401 - fixtures

KEY = "made-up-for-these-tests-0123456789abcdef"
LAW = {
    "external_id": "5001", "title": "חוק חדש", "term": 25, "source_url": "https://main.knesset.gov.il/law?id=5001",
    "domains": ["health", "finance"],
}


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setattr(settings.security, "admin_key", SecretStr(KEY))
    security._wrong_keys.clear()
    yield
    security._wrong_keys.clear()


@pytest.fixture
def owner(client):
    """No Origin: a program, not a page of the site."""
    del client.headers["Origin"]
    client.headers["X-Admin-Key"] = KEY
    return client


async def stored(db, bill="5001") -> Decision | None:
    db.expire_all()
    return await db.scalar(select(Decision).where(Decision.external_id == bill).execution_options(**ALSO_UNCONFIRMED))


async def tags(db, bill="5001") -> dict[str, str]:
    rows = await db.execute(select(DecisionDomain.domain, DecisionDomain.basis).join(
        Decision, Decision.id == DecisionDomain.decision_id).where(Decision.external_id == bill)
        .execution_options(**ALSO_UNCONFIRMED))
    return {domain.value: basis.value for domain, basis in rows}


async def everything(db) -> int:
    return await db.scalar(select(func.count(Decision.id)).execution_options(**ALSO_UNCONFIRMED))


async def test_the_tags_are_the_same_everywhere(client):
    path = Path(__file__).parents[1] / "alembic/versions/0014_domains.py"
    spec = importlib.util.spec_from_file_location("m0014", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    names = [d.value for d in Domain]
    assert list(migration.DOMAINS) == names == models.DecisionDomain.__table__.c.domain.type.enums
    assert (await client.get("/api/domains")).json() == [{"key": d.value, "description": d.description} for d in Domain]
    documented = (await client.get("/openapi.json")).json()["components"]["schemas"]
    assert documented["Domain"]["enum"] == names
    assert all(f"`{d.value}` ({d.description})" in documented["LawIn"]["properties"]["domains"]["description"] for d in Domain)


async def test_adds_a_law(owner, db):
    more = {"official_summary": " תקציר ", "published_at": "1950-07-05", "committee": "ועדת הכספים"}
    r = await owner.post("/api/laws", json=LAW | more)
    assert r.status_code == 201
    assert r.json() == LAW | more | {
        "id": (await stored(db)).id, "official_summary": "תקציר", "domains": ["finance", "health"], "domains_by": "person", "confirmed": False}
    assert await tags(db) == {"finance": "person", "health": "person"}


@pytest.mark.parametrize("change, field, says", [
    ({"domains": ["sport"]}, "domains.0", "isn't known"),
    ({"domains": ["health", "health"]}, "domains", "more than once"),
    ({"domains": []}, "domains", "at least 1"),
    ({"domains": None}, "domains", "list"),
    ({"domains": ["health", "finance", "social", "justice"]}, "domains", "at most 3"),
    ({"external_id": "abc"}, "external_id", "bill number"),
    ({"external_id": "٥"}, "external_id", "bill number"),
    ({"external_id": "0"}, "external_id", "bill number"),
    ({"external_id": "5001\n"}, "external_id", "bill number"),
    ({"external_id": 5001}, "external_id", "string"),
    ({"term": 0}, "term", "greater than or equal to 1"),
    ({"term": 27}, "term", "from 1 to 26"),
    ({"term": "25"}, "term", "integer"),
    ({"term": True}, "term", "integer"),
    ({"title": "  "}, "title", "empty"),
    ({"title": "א\x00"}, "title", "can't be saved"),
    ({"title": "\ud800"}, "title", "can't be saved"),
    ({"source_url": "http://main.knesset.gov.il/a"}, "source_url", "https"),
    ({"source_url": "https://example.com/knesset.gov.il"}, "source_url", "knesset"),
    ({"source_url": "https://notknesset.gov.il/"}, "source_url", "knesset"),
    ({"source_url": "https://knesset.gov.il.example.com/"}, "source_url", "knesset"),
    ({"source_url": "https://knesset.gov.il@example.com/"}, "source_url", "knesset"),
    ({"source_url": "https://knesset.gov.il\\@example.com/"}, "source_url", "knesset"),
    ({"published_at": "2023-02-29"}, "published_at", "exists"),
    ({"published_at": "2024-01-02T00:00:00Z"}, "published_at", "YYYY-MM-DD"),
    ({"published_at": 1700000000}, "published_at", "YYYY-MM-DD"),
    ({"published_at": "20240102"}, "published_at", "YYYY-MM-DD"),
    ({"published_at": "1948-05-13"}, "published_at", "1948-05-14"),
    ({"published_at": "tomorrow"}, "published_at", "today"),
    ({"committee": "א" * 256}, "committee", "255"),
    ({"domains_by": "knesset"}, "domains_by", "'person' or 'ai'"),
])
async def test_refuses_what_is_not_valid(owner, db, change, field, says):
    if change.get("published_at") == "tomorrow":
        change = {"published_at": f"{israeli_day(datetime.now(timezone.utc)) + timedelta(days=1)}"}
    r = await owner.post("/api/laws", content=json.dumps(LAW | change))
    detail = r.json()["detail"]
    assert (r.status_code, detail["code"], [p["field"] for p in detail["problems"]]) == (422, "invalid_request", [field])
    assert says in detail["problems"][0]["message"] and detail["message"]
    if field == "domains.0":
        assert detail["problems"][0]["allowed"] == [d.value for d in Domain]
    assert await everything(db) == 0


@pytest.mark.parametrize("missing", list(LAW))
async def test_every_required_field(owner, db, missing):
    r = await owner.post("/api/laws", json={k: v for k, v in LAW.items() if k != missing})
    assert (r.status_code, r.json()["detail"]["problems"]) == (422, [{"field": missing, "message": "This is required."}])


async def test_today_and_the_first_day_are_dates(owner):
    for bill, day in (("1", "1948-05-14"), ("2", str(israeli_day(datetime.now(timezone.utc))))):
        r = await owner.post("/api/laws", json=LAW | {"external_id": bill, "published_at": day})
        assert (r.status_code, r.json()["published_at"]) == (201, day)


async def test_errors_never_repeat_what_was_sent(owner, caplog):
    for body in ({**LAW, KEY: 1}, {**LAW, "domains": [KEY]}, {**LAW, "external_id": KEY}, {**LAW, "source_url": KEY},
                 {**LAW, "published_at": KEY}, {**LAW, "term": KEY}, [KEY], KEY):
        r = await owner.post("/api/laws", json=body)
        assert r.status_code == 422 and KEY not in r.text
    r = await owner.post("/api/laws", content=f'{{"{KEY}"')
    assert r.status_code == 422 and KEY not in r.text and r.json()["detail"]["code"] == "invalid_request"
    r = await owner.put(f"/api/laws/by-bill/{KEY}/domains", json={"domains": ["health"]})
    assert r.status_code == 404 and KEY not in r.text
    ours = [r.getMessage() for r in caplog.records if r.name != "httpx"]  # the test's own client logs addresses
    assert not any(KEY in message for message in ours) and KEY not in repr(settings)


async def test_a_bill_we_have_is_refused_and_untouched(owner, db):
    first = (await owner.post("/api/laws", json=LAW)).json()
    r = await owner.post("/api/laws", json=LAW | {"title": "אחר", "domains": ["social"]})
    detail = r.json()["detail"]
    assert (r.status_code, detail["code"], detail["id"], detail["confirmed"]) == (409, "law_exists", first["id"], False)
    assert (await stored(db)).title == LAW["title"] and set(await tags(db)) == {"finance", "health"}


async def test_tags_that_ai_chose_are_not_a_persons(owner, db):
    r = await owner.post("/api/laws", json=LAW | {"domains_by": "ai"})
    assert (r.status_code, r.json()["domains_by"]) == (201, "ai")
    assert await tags(db) == {"finance": "ai", "health": "ai"}
    # A person who sets them takes over.
    r = await owner.put("/api/laws/by-bill/5001/domains", json={"domains": ["health"]})
    assert r.json()["domains_by"] == "person" and await tags(db) == {"health": "person"}


async def test_without_the_new_field_all_is_as_before(owner, db):
    assert (await owner.post("/api/laws", json=LAW)).json()["domains_by"] == "person"
    assert await tags(db) == {"finance": "person", "health": "person"}


async def test_tags_that_ai_chose_rank_as_those_of_an_analysis(owner, db):
    async def law():
        db.expire_all()
        return await db.scalar(select(Decision).where(Decision.external_id == "5001").options(
            selectinload(Decision.domain_rows), selectinload(Decision.subject_rows)).execution_options(**ALSO_UNCONFIRMED))

    def analysis(*domains):
        return Accepted(LawAnalysis(plain_summary="תקציר", tags=[], domains=list(domains)), "m")

    await owner.post("/api/laws", json=LAW | {"domains_by": "ai"})
    ours = await law()
    assert (ours.domains, ours.domains_by) == ([Domain.finance, Domain.health], "ai")
    apply_analysis(ours, analysis(Domain.social))  # a later analysis replaces them
    await db.commit()
    assert await tags(db) == {"social": "ai"}
    db.add(DecisionSubject(decision_id=ours.id, subject="חינוך"))  # the Knesset's come first
    await db.commit()
    ours = await law()
    assert (ours.domains, ours.domains_by) == ([Domain.education], "knesset")
    await owner.put("/api/laws/by-bill/5001/domains", json={"domains": ["health"]})  # and a person's before both
    ours = await law()
    assert (ours.domains, ours.domains_by) == ([Domain.health], "person")
    apply_analysis(ours, analysis(Domain.social))
    await db.commit()
    assert await tags(db) == {"health": "person"}


async def test_sets_the_tags(owner, db, feed):
    for bill in ("1", "5001"):  # one from the feed, and one that isn't confirmed
        if bill == "5001":
            await owner.post("/api/laws", json=LAW)
        for _ in range(2):
            r = await owner.put(f"/api/laws/by-bill/{bill}/domains", json={"domains": ["social", "commerce"]})
            assert (r.status_code, r.json()["domains"]) == (200, ["commerce", "social"])
            assert await tags(db, bill) == {"commerce": "person", "social": "person"}
        for wrong in ([], ["x"], ["health", "health"], ["health", "finance", "social", "justice"]):
            assert (await owner.put(f"/api/laws/by-bill/{bill}/domains", json={"domains": wrong})).status_code == 422
        assert (await owner.put(f"/api/laws/by-bill/{bill}/domains", json={"domains": ["health"], "title": "x"})).status_code == 422
        assert set(await tags(db, bill)) == {"commerce", "social"}
    page = (await owner.get(f"/api/laws/{(await stored(db, '1')).id}")).json()
    assert page["domains"] == ["commerce", "social"] and page["tags"] == []
    assert page["domains_by"] == "person"
    assert [(law["domains"], law["domains_by"]) for law in (await owner.get("/api/laws")).json() if "domains" in law] == [(["commerce", "social"], "person")]
    for unknown in ("777", "abc", "%00", "1 "):
        r = await owner.put(f"/api/laws/by-bill/{unknown}/domains", json={"domains": ["health"]})
        assert (r.status_code, r.json()["detail"]["code"]) == (404, "law_not_found")


async def test_removes_only_what_was_added_by_hand(owner, db, feed):
    await owner.post("/api/laws", json=LAW)
    assert (await owner.delete("/api/laws/by-bill/5001")).status_code == 204
    assert await stored(db) is None and await db.scalar(select(func.count()).select_from(DecisionDomain)) == 0
    assert (await owner.delete("/api/laws/by-bill/5001")).status_code == 404
    r = await owner.delete("/api/laws/by-bill/1")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "law_confirmed") and await stored(db, "1")


CALLS = [("POST", "/api/laws"), ("PUT", "/api/laws/by-bill/5001/domains"), ("DELETE", "/api/laws/by-bill/5001")]


@pytest.mark.parametrize("method, path", CALLS)
async def test_the_key(client, db, auth, monkeypatch, method, path):
    async def call(headers=None):
        # Not even valid JSON: the key comes first.
        r = await client.request(method, path, content="{", headers=headers)
        assert KEY not in r.text
        return r.status_code, r.json()["detail"]["code"]

    assert await call() == await call(auth) == await call({"X-Admin-Key": KEY[:-1]}) == (401, "wrong_key")
    assert await call({"X-Admin-Key": "é".encode()}) == (401, "wrong_key")
    for off in ("", "x" * 31, " " * 40):
        monkeypatch.setattr(settings.security, "admin_key", SecretStr(off))
        assert await call({"X-Admin-Key": off}) == (503, "writes_off")


async def test_there_is_no_key_by_default(monkeypatch):
    assert type(settings.security).model_fields["admin_key"].default.get_secret_value() == ""


async def test_the_right_key_works_while_wrong_ones_are_refused(owner, monkeypatch):
    async def wrong():
        return (await owner.post("/api/laws", json=LAW, headers={"X-Admin-Key": "wrong"}))
    assert [(await wrong()).status_code for _ in range(12)] == [401] * 10 + [429] * 2
    assert (await wrong()).headers["Retry-After"] == "60"
    assert (await owner.post("/api/laws", json=LAW)).status_code == 201
    now = security.time.monotonic()
    monkeypatch.setattr(security.time, "monotonic", lambda: now + 61)
    assert (await wrong()).status_code == 401


async def test_pages_of_any_site_may_not_call_these(client):
    ours = {"Origin": settings.frontend_url, "Access-Control-Request-Headers": "x-admin-key"}
    for method, path in CALLS:
        r = await client.options(path, headers=ours | {"Access-Control-Request-Method": method})
        assert r.status_code == 405 and not [h for h in r.headers if h.startswith("access-control")]
        r = await client.request(method, path, headers={"X-Admin-Key": KEY})
        assert not [h for h in r.headers if h.startswith("access-control")]
    # The others stay as they were.
    assert (await client.get("/api/laws")).headers["access-control-allow-origin"] == settings.frontend_url
    r = await client.options("/api/profile", headers=ours | {"Access-Control-Request-Method": "PUT"})
    assert r.status_code == 200
    # And the exemption from the check of the site is only for these.
    for method, path in (("PUT", "/api/profile"), ("POST", "/api/laws/1"), ("PUT", "/api/laws")):
        r = await client.request(method, path, headers={"Origin": "https://example.com", "X-Admin-Key": KEY})
        assert r.status_code == 403
    assert all(type(route) is admin.AdminRoute for route in admin.router.routes)


async def test_visitors_see_an_unconfirmed_law_nowhere(owner, db, feed):
    async def seen():
        ids = [law["id"] for law in (await owner.get("/api/laws")).json()]
        return {"list": ids} | {path: (await owner.get(f"/api/{path}")).json() for path in (
            "laws/summaries", "coverage", "legislators/1", "laws/example")}

    before = await seen()
    # Of an older Knesset, and one named as the repeal of a law we have.
    for change in ({}, {"external_id": "5002", "term": 3}, {"external_id": "5003", "title": "חוק 5 (ביטול)"}):
        r = await owner.post("/api/laws", json=LAW | {"official_summary": "תקציר"} | change)
        id_ = r.json()["id"]
        for path in (f"/api/laws/{id_}", f"/api/laws/{id_}/vote"):
            assert (await owner.get(path)).status_code == 404
    assert await seen() == before
    run = await feed.sync()
    assert await seen() == before and (await stored(db, "5")).maybe_repealed_by_id is None
    # Nor does the sync.
    assert (run.outcome.value, run.new, run.changed, run.missing, run.our_count) == ("success", 0, 0, 0, LAWS)
    assert not run.report["still_missing"] and not run.report["waiting"]
    assert 5001 not in run.report["no_final_vote"] and not [a for a in feed.asked if "500" in a]
    law = await stored(db)
    assert (law.missing_since, law.vote_checked_at, law.awaiting_check, law.confirmed) == (None, None, False, False)
    today = israeli_day(datetime.now(timezone.utc)).isoformat()
    assert run.report["added_by_hand"][0] == {"bill": 5001, "title": LAW["title"], "added": today}
    assert f"- 5001 · {LAW['title']} · added {today}" in lines(run)


async def test_never_analysed(owner, db, feed):
    r = await owner.post("/api/laws", json=LAW | {"official_summary": "תקציר"})
    id_ = r.json()["id"]
    assert id_ not in await laws_to_analyse(get_db_handler(), 1000, None)


async def test_many_do_not_change_the_limits(owner, db, feed):
    """One of 120 may be missing. With 200 more laws two could be, if they counted."""
    for n in range(200):
        assert (await owner.post("/api/laws", json=LAW | {"external_id": str(6000 + n)})).status_code == 201
    del feed.bills[3], feed.bills[4]
    assert "TooManyMissing" in (await feed.sync()).failed["laws"]


async def test_the_first_import_is_still_the_first(owner, db, lists):  # noqa: F811
    from .test_sync import Feed
    await owner.post("/api/laws", json=LAW)
    feed = Feed()
    feed.bills[5001] = feed.bill(5001, "שם הכנסת")
    await feed.sync()
    assert not await db.scalar(select(func.count()).select_from(Decision).where(Decision.awaiting_check))


async def test_the_feed_takes_over(owner, db, feed):
    id_ = (await owner.post("/api/laws", json=LAW | {
        "official_summary": "שלי", "committee": "שלי", "published_at": "2020-01-01"})).json()["id"]
    feed.bills[5001] = feed.bill(5001, "שם הכנסת", summary=None)
    feed.votes[9], feed.results[9] = feed.vote(9, 5001), {1: 7}
    run = await feed.sync()
    law = await stored(db)
    assert (law.id, law.title, law.official_summary, law.committee, law.confirmed) == (id_, "שם הכנסת", None, None, True)
    assert law.source_url.endswith("lawitemid=5001") and israeli_day(law.published_at).isoformat() == "2024-01-02"
    # As any law found that day.
    assert (run.new, run.report["new"][0]["bill"], law.awaiting_check) == (1, 5001, True) and law.found_at
    assert law.vote_checked_at and not run.report["added_by_hand"]
    assert await everything(db) == LAWS + 1 and await tags(db) == {"finance": "person", "health": "person"}
    assert (await owner.get(f"/api/laws/{id_}")).json()["domains"] == ["finance", "health"]
    assert (await owner.delete("/api/laws/by-bill/5001")).status_code == 409
    # And from then on: a changed summary keeps the tags, and so does going missing.
    feed.bills[5001]["SummaryLaw"] = "חדש"
    assert (await feed.sync()).changed == 1
    del feed.bills[5001]
    assert (await feed.sync()).missing == 1
    assert set(await tags(db)) == {"finance", "health"}


async def test_the_feed_takes_over_in_an_older_knesset(owner, db, feed):
    """Also when it was added with the wrong Knesset."""
    id_ = (await owner.post("/api/laws", json=LAW)).json()["id"]
    feed.bills[5001] = feed.bill(5001, "חוק ישן", term=24)
    for _ in range(8):
        await next_day(feed, db)
    law = await stored(db)
    assert (law.id, law.term, law.title, law.confirmed, law.awaiting_check, law.found_at) == (id_, 24, "חוק ישן", True, False, None)
    assert await everything(db) == LAWS + 1 and await tags(db) == {"finance": "person", "health": "person"}
