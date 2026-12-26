"""What the browser may keep, for each kind of answer when this process serves the site too."""
import os
from email.utils import formatdate

import httpx
import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.configuration import settings
from app.main import app as real
from app.site import add_site

PAGE = "<!doctype html><script src='/assets/a-1.js'></script>"


@pytest.fixture
def build(tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text(PAGE)
    (build / "robots.txt").write_text("User-agent: *")
    (build / "assets" / "a-1.js").write_text("1")
    return build


@pytest.fixture
async def site(build, db, monkeypatch):
    # The real one, with the site added after its own routes.
    monkeypatch.setattr(real.router, "routes", [*real.router.routes])
    add_site(real, build)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=real), base_url="http://test") as client:
        yield client


def rule(answer):
    return answer.headers["cache-control"]


@pytest.mark.parametrize("path", ["/", "/laws", "/laws/7?x=1", "/index.html", "/a%00b", "/" + "a" * 300, "/..%2fsecret.txt", "/apiary"])
async def test_a_page_is_asked_about_each_time(site, path):
    answer = await site.get(path)
    assert (answer.status_code, answer.text, rule(answer)) == (200, PAGE, "no-cache")
    assert answer.headers["content-type"].startswith("text/html")


async def test_a_page_that_did_not_change_is_not_sent_again(site, build):
    first = await site.get("/laws/7")
    for known in ({"If-None-Match": first.headers["etag"]}, {"If-None-Match": f'"x", W/{first.headers["etag"]}'},
                  {"If-Modified-Since": first.headers["last-modified"]}):
        again = await site.get("/laws/7", headers=known)
        assert (again.status_code, again.content, rule(again)) == (304, b"", "no-cache"), known
        assert again.headers["etag"] == first.headers["etag"]
    assert (await site.get("/laws/7", headers={"If-Modified-Since": "nonsense"})).status_code == 200


async def test_a_return_to_an_older_build_is_a_change(site, build):
    first = await site.get("/")
    # The same size, and a date from long before.
    (build / "index.html").write_text(PAGE.replace("a-1", "a-0"))
    os.utime(build / "index.html", (0, 0))
    known = {"If-None-Match": first.headers["etag"], "If-Modified-Since": first.headers["last-modified"]}
    answer = await site.get("/", headers=known)
    assert answer.status_code == 200 and "a-0" in answer.text
    assert answer.headers["last-modified"] == formatdate(0, usegmt=True)


async def test_assets_are_kept_and_a_missing_one_is_never_the_page(site):
    kept = await site.get("/assets/a-1.js")
    assert (kept.status_code, kept.text, rule(kept)) == (200, "1", "public, max-age=31536000, immutable")
    for path in ("/assets/missing-123.js", "/assets/", "/assets", "/assets/..%2findex.html"):
        missing = await site.get(path)
        assert (missing.status_code, rule(missing)) == (404, "no-store"), path
        assert "<!doctype" not in missing.text


async def test_other_files_are_asked_about(site):
    answer = await site.get("/robots.txt")
    assert (answer.text, rule(answer)) == ("User-agent: *", "no-cache")


async def test_the_api(site, monkeypatch):
    for path, status in (("/api/axes", 200), ("/api/laws/999", 404), ("/api/laws/x", 404), ("/api/nothing/here", 404), ("/api", 404)):
        answer = await site.get(path)
        assert (answer.status_code, rule(answer)) == (status, "no-cache"), path
        assert answer.headers["content-type"] == "application/json"
    laws = await site.get("/api/laws")
    assert laws.headers["etag"] and rule(laws) == "no-cache"
    assert (await site.get("/api/laws", headers={"If-None-Match": laws.headers["etag"]})).status_code == 304

    async def broken(*_, **__):
        raise SQLAlchemyError("no")
    monkeypatch.setattr("sqlalchemy.ext.asyncio.AsyncSession.get", broken)
    answer = await site.get("/api/laws/1")
    assert (answer.status_code, rule(answer)) == (500, "no-cache")


async def test_nothing_personal_is_kept(site):
    for path in ("/api/auth/me", "/api/profile", "/api/auth/nothing"):
        assert rule(await site.get(path)) == "no-store", path
    # Refused before it reaches the route.
    refused = await site.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert (refused.status_code, rule(refused)) == (403, "no-store")


@pytest.mark.parametrize("path", ["laws/{}", "laws/{}/vote", "legislators/{}", "committees/{}", "ministries/{}"])
async def test_an_address_that_cannot_exist_is_missing(site, path):
    for odd in ("x", "1.5", "0", "-1", "9" * 12, "9" * 25, "-" + "9" * 25):
        assert (await site.get(f"/api/{path.format(odd)}")).status_code == 404, odd


@pytest.mark.parametrize("on", [True, False])
async def test_search_engines_are_asked_to_stay_out_only_when_set(site, monkeypatch, on):
    monkeypatch.setattr(settings, "noindex", on)
    page = await site.get("/laws")
    answers = [
        page, await site.get("/laws", headers={"If-None-Match": page.headers["etag"]}), await site.get("/assets/a-1.js"),
        await site.get("/robots.txt"), await site.get("/assets/none.js"), await site.get("/api/laws"), await site.get("/api/none"),
        await site.post("/api/auth/logout", headers={"Origin": "https://other.example"}),
        await site.options("/api/laws", headers={"Origin": settings.frontend_url, "Access-Control-Request-Method": "GET"}),
    ]
    assert [a.status_code for a in answers] == [200, 304, 200, 200, 404, 200, 404, 403, 200]
    assert {a.headers.get("x-robots-tag") for a in answers} == {"noindex, nofollow" if on else None}
