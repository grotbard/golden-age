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
from app.models import PoliticalProfile, User
from app.routers import auth as auth_router

VIEWS = {"economy": {"position": -2, "importance": 1}}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PERSON = {"sub": "g1", "email": "One@Example.com", "email_verified": True, "name": "אחת", "picture": "https://x/p.jpg"}


@pytest.fixture
def google(monkeypatch):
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


async def sign_in(client) -> str:
    """The whole way round, and how it ended."""
    start = await client.get("/api/auth/google/login")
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
    assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_refuses_an_identity_google_did_not_sign(client, google):
    google.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert await sign_in(client) == "failed"
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_the_same_email_never_opens_another_persons_account(client, google, db, caplog):
    await sign_in(client)
    await client.put("/api/profile", json={"positions": VIEWS, "consent": True})
    await client.post("/api/auth/logout")

    # Another person with the same email gets an account of their own.
    google.claims["sub"] = "g2"
    assert await sign_in(client) == "ok"
    assert (await client.get("/api/profile")).json() is None
    assert await db.scalar(select(func.count()).select_from(User)) == 2
    assert (await client.delete("/api/auth/me")).status_code == 204
    assert "one@example.com" not in caplog.text.lower()

    # The first one, with a new email, still has theirs.
    google.claims.update(sub="g1", email="new@example.com")
    assert await sign_in(client) == "ok"
    assert (await client.get("/api/profile")).json()["positions"] == VIEWS


async def test_signing_in_saves_no_views(client, google, db):
    await sign_in(client)
    assert (await client.get("/api/profile")).json() is None
    assert await db.scalar(select(func.count()).select_from(PoliticalProfile)) == 0


async def test_the_session_holds_no_personal_details(client, google):
    await sign_in(client)
    payload = security.decode_session_token(client.cookies["golden_session"])
    assert set(payload) == {"sub", "version", "iat", "exp"}


async def test_raising_the_version_ends_open_sessions(client, auth, db):
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 200
    user = await db.scalar(select(User))
    user.session_version += 1
    await db.commit()
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 401


@pytest.mark.parametrize("payload", [{"sub": "1"}, {"sub": "x", "version": 0, "iat": 1}, {"version": 0, "iat": 1}])
async def test_refuses_a_session_without_the_details_it_needs(client, auth, payload):
    token = jwt.encode(payload, settings.security.secret_key.get_secret_value(), "HS256")
    assert (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_deleting_an_account_needs_a_recent_sign_in(client, google, db, monkeypatch):
    await sign_in(client)
    await client.put("/api/profile", json={"positions": VIEWS, "consent": True})
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    monkeypatch.setattr(security, "datetime", SimpleNamespace(now=lambda tz: later, fromtimestamp=datetime.fromtimestamp))
    assert (await client.delete("/api/auth/me")).status_code == 403
    assert (await client.get("/api/profile")).json()["positions"] == VIEWS
    monkeypatch.undo()
    assert (await client.delete("/api/auth/me")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(PoliticalProfile)) == 0


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "", f"{settings.frontend_url}.evil.example"])
async def test_refuses_changes_from_another_site(client, auth, db, origin):
    body = {"positions": VIEWS, "consent": True}
    headers = {**auth, "Origin": origin}
    assert (await client.put("/api/profile", headers=headers, json=body)).status_code == 403
    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 403
    assert (await client.delete("/api/auth/me", headers=headers)).status_code == 403
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 200


async def test_refuses_changes_that_name_no_site(client, auth):
    del client.headers["Origin"]
    assert (await client.delete("/api/profile", headers=auth)).status_code == 403


async def test_views_never_reach_a_log(client, auth, db, monkeypatch, caplog, capsys):
    caplog.set_level(logging.INFO)  # as the server runs. SQLite's driver, only used in tests, says more below it.
    said = {"positions": {"economy": {"position": -2, "importance": 1}}, "consent": True}
    save = lambda: client.put("/api/profile", headers=auth, json=said)  # noqa: E731

    assert (await save()).status_code == 200
    # Views that are refused, stored views that no longer fit, and a database that fails while saving.
    refused = {"positions": {"economy": {"position": 77, "importance": 1}}, "consent": True}
    assert (await client.put("/api/profile", headers=auth, json=refused)).status_code == 422
    await db.execute(text("""UPDATE political_profiles SET positions = '{"economy": {"position": 77}}'"""))
    await db.commit()
    assert (await client.get("/api/profile", headers=auth)).status_code == 500
    await db.execute(text("DROP TABLE political_profiles"))
    await db.execute(text("CREATE TABLE political_profiles (user_id INTEGER PRIMARY KEY, positions JSON, origin TEXT, "
                          "consented_at TEXT, updated_at TEXT, extra TEXT NOT NULL)"))
    await db.commit()
    failed = await save()
    assert failed.status_code == 500 and "economy" not in failed.text

    assert "INSERT INTO political_profiles" in caplog.text, "the failure itself must be logged"
    out = capsys.readouterr()
    for log in (caplog.text, out.out, out.err):
        assert "economy" not in log and "importance" not in log and "77" not in log
