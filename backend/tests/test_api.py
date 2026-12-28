import httpx
import pytest
from sqlalchemy import func, select

from app.configuration import settings
from app.consent import consent_version
from app.models import CitizenAnswers
from app.routers import auth as auth_router

from .test_accounts import said

VIEWS = {"economy": {"position": 2, "importance": 1}}


async def test_profile_requires_login(client):
    assert (await client.get("/api/profile")).status_code == 401


async def test_profile_lifecycle(client, auth, db, storing):
    assert (await client.get("/api/profile", headers=auth)).json() is None

    refused = await client.put("/api/profile", headers=auth, json=said(VIEWS, consent=False))
    assert refused.status_code == 400
    assert await db.scalar(select(func.count()).select_from(CitizenAnswers)) == 0

    saved = await client.put("/api/profile", headers=auth, json=said(VIEWS))
    assert saved.status_code == 200
    assert (await client.get("/api/profile", headers=auth)).json()["positions"] == VIEWS

    assert (await client.delete("/api/profile", headers=auth)).status_code == 204
    assert (await client.get("/api/profile", headers=auth)).json() is None


async def test_unknown_axis_rejected(client, auth):
    body = said({"nope": {"position": 1, "importance": 1}})
    assert (await client.put("/api/profile", headers=auth, json=body)).status_code == 422


async def test_deleting_account_deletes_views(client, auth, db, storing):
    await client.put("/api/profile", headers=auth, json=said(VIEWS))
    assert (await client.delete("/api/auth/me", headers=auth)).status_code == 204
    assert await db.scalar(select(func.count()).select_from(CitizenAnswers)) == 0
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 401


@pytest.mark.parametrize("query,outcome", [
    ("error=access_denied", "cancelled"),
    ("error=server_error", "failed"),
    ("code=x&state=forged", "failed"),
    ("", "failed"),
])
async def test_failed_google_sign_in_returns_to_the_site(client, query, outcome, storing):
    res = await client.get(f"/api/auth/google/callback?{query}")
    assert res.status_code == 307
    assert res.headers["location"] == f"{settings.frontend_url}/login?login={outcome}"
    assert "golden_session" not in res.headers.get("set-cookie", "")


async def test_google_errors_return_to_the_site(client, monkeypatch):
    async def unreachable(*args):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(auth_router, "_google_claims", unreachable)
    res = await client.get("/api/auth/google/callback?code=x&state=y")
    assert res.headers["location"].endswith("/login?login=failed")


async def test_google_sign_in_opens_a_session(client, monkeypatch, storing):
    async def claims(*args):
        return {"sub": "g9", "email": "New@example.com"}

    monkeypatch.setattr(auth_router, "_google_claims", claims)
    res = await client.get("/api/auth/google/callback?code=x&state=y", headers={"Cookie": f"golden_oauth_state=y.{consent_version()}"})
    assert res.headers["location"].endswith("/login?login=ok")
    assert (await client.get("/api/auth/me")).json()["email"] == "new@example.com"
