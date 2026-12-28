"""Signing in through a fake Google that signs its tokens like the real one, and what an account protects."""
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import func, select, text

from app import security
from app.configuration import settings
from app.consent import consent_version
from app.models import Citizen, CitizenAnswers, CitizenConsent
from app.routers import auth as auth_router

VIEWS = {"economy": {"position": -2, "importance": 1}}
OTHER_VIEWS = {"economy": {"position": 2, "importance": 2}}

def said(positions=VIEWS, revision=None, **more):
    """What the page sends to keep the answers."""
    return {"positions": positions, "consent": True, "consent_version": consent_version(), "revision": revision} | more


KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PERSON = {"sub": "g1", "email": "One@Example.com", "email_verified": True, "name": "אחת", "picture": "https://x/p.jpg"}


@pytest.fixture
def google(monkeypatch, storing):
    """The two addresses of Google that the server calls. `claims` is who signs in."""
    fake = SimpleNamespace(claims=dict(PERSON), key=KEY, asked=None)

    def answer(request: httpx.Request) -> httpx.Response:
        if str(request.url) == auth_router.GOOGLE_JWKS_URL:
            return httpx.Response(200, json={"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())), "kid": "k"}]})
        assert str(request.url) == auth_router.GOOGLE_TOKEN_URL
        fake.asked = parse_qs(request.content.decode())
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": "client", "iat": now, "exp": now + 60, **fake.claims}
        return httpx.Response(200, json={"id_token": jwt.encode(claims, fake.key, "RS256", {"kid": "k"})})

    monkeypatch.setattr(auth_router, "httpx", SimpleNamespace(
        AsyncClient=lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(answer), **kwargs), HTTPError=httpx.HTTPError))
    monkeypatch.setattr(settings.google, "client_id", "client")
    monkeypatch.setattr(settings.google, "client_secret", security.settings.security.secret_key)
    return fake


async def sign_in(client, agreed=True) -> str:
    """The whole way round, and how it ended. `agreed`: by the button beside the text."""
    start = await client.get("/api/auth/google/login", params={"agreed": consent_version()} if agreed else None)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = await client.get(f"/api/auth/google/callback?code=c&state={state}")
    return back.headers["location"].removeprefix(f"{settings.frontend_url}/login?login=")


async def test_signs_in_and_out(client, google):
    assert await sign_in(client) == "ok"
    assert google.asked["redirect_uri"] == [settings.google_redirect_uri]
    me = await client.get("/api/auth/me")
    assert me.json() == {"id": 1, "email": "one@example.com", "full_name": "אחת"}
    assert me.headers["cache-control"] == "no-store"
    await client.post("/api/auth/logout")
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.parametrize("wrong", [
    {"email_verified": False}, {"aud": "another site"}, {"iss": "https://evil.example"}, {"exp": 1},
])
async def test_refuses_an_identity_that_isnt_for_us(client, google, db, wrong):
    google.claims.update(wrong)
    assert await sign_in(client) == "failed"
    assert await db.scalar(select(func.count()).select_from(Citizen)) == 0


async def test_refuses_an_identity_google_did_not_sign(client, google):
    google.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert await sign_in(client) == "failed"
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_the_same_email_never_opens_another_persons_account(client, google, db, caplog):
    await sign_in(client)
    assert (await client.put("/api/profile", json=said())).status_code == 200
    await client.post("/api/auth/logout")

    # Another person with the same email gets an account of their own.
    google.claims["sub"] = "g2"
    assert await sign_in(client) == "ok"
    assert (await client.get("/api/profile")).json() is None
    assert await db.scalar(select(func.count()).select_from(Citizen)) == 2
    assert (await client.delete("/api/auth/me")).status_code == 204
    assert "one@example.com" not in caplog.text.lower()

    # The first one, with a new email, still has theirs.
    google.claims.update(sub="g1", email="new@example.com")
    assert await sign_in(client) == "ok"
    assert (await client.get("/api/profile")).json()["positions"] == VIEWS


async def test_records_the_click_that_opened_the_account_once_for_each_text(client, google, db, monkeypatch):
    async def recorded():
        return [(c["kind"], c["version"], c["withdrawn_at"]) for c in (await client.get("/api/auth/me/everything")).json()["consents"]]
    first = consent_version()
    assert (await client.get("/api/auth/config")).json()["joining_version"] == first
    for _ in range(2):
        assert await sign_in(client) == "ok"
    assert await recorded() == [("joining", first, None)]
    # Signing in again to delete the account shows no text, so it records nothing.
    monkeypatch.setattr(settings.operator, "host_company", "אחרת")
    assert await sign_in(client, agreed=False) == "ok"
    assert len(await recorded()) == 1
    assert await sign_in(client) == "ok"
    assert await recorded() == [("joining", first, None), ("joining", consent_version(), None)]
    # It isn't a consent to keep answers, and withdrawing that one leaves it.
    assert (await client.put("/api/profile", json=said())).json()["ask_again"] is False
    await client.delete("/api/profile")
    assert [(kind, bool(gone)) for kind, _, gone in await recorded()] == [("joining", False), ("joining", False), ("answers", True)]
    assert (await client.delete("/api/auth/me")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(CitizenConsent)) == 0


async def test_opens_no_account_without_the_text_as_it_is_now(client, google, db, monkeypatch):
    assert await sign_in(client, agreed=False) == "read_first"
    old = await client.get("/api/auth/google/login?agreed=2-old")
    assert old.headers["location"].endswith("/login?login=read_first")
    # Changed while they were at Google.
    start = await client.get("/api/auth/google/login", params={"agreed": consent_version()})
    monkeypatch.setattr(settings.operator, "host_company", "אחרת")
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = await client.get(f"/api/auth/google/callback?code=c&state={state}")
    assert back.headers["location"].endswith("/login?login=read_first")
    assert await db.scalar(select(func.count()).select_from(Citizen)) == 0
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_signing_in_saves_no_views(client, google, db):
    await sign_in(client)
    assert (await client.get("/api/profile")).json() is None
    assert await db.scalar(select(func.count()).select_from(CitizenAnswers)) == 0


async def test_the_session_holds_no_personal_details(client, google):
    await sign_in(client)
    payload = security.decode_session_token(client.cookies["golden_session"])
    assert set(payload) == {"sub", "version", "iat", "exp"}


async def test_raising_the_version_ends_open_sessions(client, auth, db):
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 200
    citizen = await db.scalar(select(Citizen))
    citizen.session_version += 1
    await db.commit()
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 401


@pytest.mark.parametrize("payload", [{"sub": "1"}, {"sub": "x", "version": 0, "iat": 1}, {"version": 0, "iat": 1}])
async def test_refuses_a_session_without_the_details_it_needs(client, auth, payload):
    token = jwt.encode(payload, settings.security.secret_key.get_secret_value(), "HS256")
    assert (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_deleting_an_account_needs_a_recent_sign_in(client, google, db, monkeypatch):
    await sign_in(client)
    assert (await client.put("/api/profile", json=said())).status_code == 200
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    monkeypatch.setattr(security, "datetime", SimpleNamespace(now=lambda tz: later, fromtimestamp=datetime.fromtimestamp))
    assert (await client.delete("/api/auth/me")).status_code == 403
    assert (await client.get("/api/profile")).json()["positions"] == VIEWS
    monkeypatch.undo()
    assert (await client.delete("/api/auth/me")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(CitizenAnswers)) == 0


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "", f"{settings.frontend_url}.evil.example"])
async def test_refuses_changes_from_another_site(client, auth, db, origin):
    body = said()
    headers = {**auth, "Origin": origin}
    assert (await client.put("/api/profile", headers=headers, json=body)).status_code == 403
    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 403
    assert (await client.delete("/api/auth/me", headers=headers)).status_code == 403
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 200


async def test_refuses_changes_that_name_no_site(client, auth):
    del client.headers["Origin"]
    assert (await client.delete("/api/profile", headers=auth)).status_code == 403


async def test_views_never_reach_a_log(client, google, db, caplog, capsys):
    caplog.set_level(logging.INFO)  # as the server runs. SQLite's driver, only used in tests, says more below it.
    await sign_in(client)
    token = client.cookies["golden_session"]
    first = await client.put("/api/profile", json=said())
    assert first.status_code == 200
    # Views that are refused, in every place, stored ones that can't be read, and a database that fails while saving.
    for wrong in ({"economy": {"position": 77, "importance": 1}}, {"secret-axis": {"position": 1, "importance": 1}}, "economy 77", {"economy": 77}):
        refused = await client.put("/api/profile", json=said(wrong))
        assert (refused.status_code, refused.json()) == (422, {"detail": "Invalid answers"})
    await db.execute(text("UPDATE citizen_answers SET sealed = 'x.economy77'"))
    await db.commit()
    assert (await client.get("/api/profile")).json()["positions"] is None
    await db.execute(text("DROP TABLE citizen_answers"))
    await db.execute(text("CREATE TABLE citizen_answers (citizen_id INTEGER PRIMARY KEY, sealed TEXT, revision TEXT, updated_at TEXT, extra TEXT NOT NULL)"))
    await db.commit()
    failed = await client.put("/api/profile", json=said())
    assert failed.status_code == 500 and "economy" not in failed.text

    assert "INSERT INTO citizen_answers" in caplog.text, "the failure itself must be logged"
    out = capsys.readouterr()
    for log in (caplog.text, out.out, out.err):
        for private in ("economy", "importance", "77", "secret-axis", "one@example.com", "אחת", token):
            assert private.lower() not in log.lower()


async def test_a_restored_backup_opens_no_account(client, google, db):
    await sign_in(client)
    await db.execute(text("UPDATE citizen_home SET home = 'elsewhere'"))
    await db.commit()
    config = (await client.get("/api/auth/config")).json()
    assert (config["google_enabled"], config["methods"], config["storing"]) == (False, [], False)
    for path in ("/api/auth/me", "/api/profile", "/api/auth/me/everything"):
        assert (await client.get(path)).status_code == 503
    # Whoever was on the way back from Google when it closed.
    google.claims["sub"] = "g2"
    client.cookies.set("golden_oauth_state", "s")
    assert (await client.get("/api/auth/google/callback?code=c&state=s")).headers["location"].endswith("login=failed")
    assert await db.scalar(select(func.count()).select_from(Citizen)) == 1
    # The laws don't depend on it.
    assert (await client.get("/api/laws")).status_code == 200
